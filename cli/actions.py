from time import sleep
from core.password_manager.pwd_manager import PwdManager
from core.settings.settings import Settings
from core.vault_session import VaultSession
from core.etc.constants import (
	MIN_PWD_LENGTH,
	SPECIAL_CHARS,
	DIGITS
)
from core.password_manager.passwords import password_satisfies_explicit_conditions
from core.password_manager.entry import Entry
from core.etc.errors import (
	KeyLengthError,
	KeyDerivationError,
	PasswordRequirementsError,
	EntryExistsError,
	NoSuchEntryError,
	EntryHasNoTotp,
	TotpUriError,
)
from cli.input import (
	safe_copy,
	get_key,
	poll_y_n_backspace,
	poll_for_with_backspace,
	is_backspace,
	_handle_keystroke,
	get_input,
	input_password,
	prompt_user
)
from cli.display import (
	clear_screen,
	print_footer,
	display_list,
	display_list_str,
	str_color,
	display_password_rejection_reason,
	print_settings,
)
from cli.util import (
	filter_list,
	format_prev_next_str
)
from cli.watchdog import update_timeout_duration

NO_SUCH_ENTRY_MESSAGE	= "No such entry."
NO_SUCH_TOTP_MESSAGE	= "There is no TOTP config associated with this entry"

def add_entry(pwd_manager: PwdManager) -> bool:
	clear_screen()

	website = get_input("Enter website: ")
	username = get_input("Enter username: ")
	
	print("Generate random password? Y/n")

	key = get_key()

	if key == 'y':
		password = pwd_manager.generate_random_pwd()

		if safe_copy(password):
			print(f"password = {str_color(password, 'r')} was copied to clipboard")
		else:
			print(f"password = {str_color(password, 'r')}")

	else:
		password = get_input("Enter password: ")

	description = get_input("Enter description: ")

	print(f"Save the following entry? Y/n\n {website = }\n{username = }\n{password = }\n{description = }.")

	ans = poll_y_n_backspace()

	if ans == 'y':
		try:
			pwd_manager.add_entry(website, username, password, description)
		except EntryExistsError:
			print("Entry already exists!")
			sleep(2)
			return False

		return True
	
	return False

def remove_entry(pwd_manager: PwdManager, entry: Entry) -> bool:
	clear_screen()

	website = entry.get_website()
	username = entry.get_username()

	print(f"Delete entry ({website, username})? Y/n")

	ans = poll_y_n_backspace()

	if ans == "y":
		pwd_manager.remove_entry(website, username)
		return True

	print("Operation canceled.")
	return False

def get_password(pwd_manager: PwdManager, entry: Entry) -> None:
	clear_screen()

	website = entry.get_website()
	username = entry.get_username()

	try:
		pwd = pwd_manager.get_password(website, username)

	except NoSuchEntryError:
		return print(NO_SUCH_ENTRY_MESSAGE)

	print(f"Website: {website}\nUsername: {username}\nPassword: {pwd}")

	print("Press [c] to copy password to clipboard or [any key] to return to go back.")

	match get_key():
		case 'c':
			if safe_copy(pwd):
				print("Password is copied to clipboard!")
			else:
				print("Could not copy password.")
		case _:
			return

	sleep(1)

def get_totp_code(pwd_manager: PwdManager, entry: Entry) -> None:
	clear_screen()

	website = entry.get_website()
	username = entry.get_username()

	try:
		totp_code, time_remaining = pwd_manager.get_totp(website=website, username=username)
		totp_message = f"Code: {totp_code}. Valid for {time_remaining} seconds"
	except EntryHasNoTotp:
		return print(NO_SUCH_TOTP_MESSAGE)
	except NoSuchEntryError:
		return print(NO_SUCH_ENTRY_MESSAGE)

	print(f"Website: {website}\nUsername: {username}\nTOTP Code: {totp_message}")

	print("Press [c] to copy to clipboard or [any key] to return to go back.")

	match get_key():
		case 'c':
			code = totp_message.removeprefix("Code: ").split(".", maxsplit=1)[0]	# assuming the format is "Code: 123456. Valid for XY seconds."
			if safe_copy(code):
				print("Code is copied to clipboard!")
			else:
				print("Could not copy Code.")
		case _:
			return

	sleep(1)

def open_settings(
	pwd_manager:	PwdManager,
	settings:		Settings
) -> bool:
	modified = False

	while True:
		pwd_gen		= settings.get_pwd_gen_config()
		security	= settings.get_security_config()

		clear_screen()

		print_settings(pwd_gen, security)
		print_footer()
		print("Modify [s]pecial characters, password [l]ength or inactivity [t]imeout duration. Toggle [u]ppercase, [d]igits, special [c]haracters usage, or press [backspace] to go back")

		while True:
			key = get_key()
			match key:
				case 's':
					modified |= _modify_special_char(settings)
					break
				case 'l':
					modified |= _modify_password_length(settings)
					break
				case 'u':
					modified |= _toggle_uppercase(settings)
					break
				case 'd':
					modified |= _toggle_digits(settings)
					break
				case 'c':
					modified |= _toggle_special_chars(settings)
					break
				case 't':
					modified |= _modify_timeout_duration(settings)
					break
				case _:
					if is_backspace(key):
						if modified:
							pwd_gen = settings.get_pwd_gen_config()
							pwd_manager.set_pwd_gen_config(pwd_gen)

							security = settings.get_security_config()
							duration = security["timeout_duration"]
							assert isinstance(duration, int)
							update_timeout_duration(duration)

						return modified

def modify_entry(pwd_manager: PwdManager, entry: Entry) -> bool:
	modified = False

	while True:
		clear_screen()

		print(entry.get_formatted_entry_string())
		print_footer()
		print("Modify [w]ebsite, [u]sername, [p]assword, [d]escription [t]otp/two factor authentication, or press [backspace] to go back")

		while True:
			key = get_key()
			match key:
				case 'w':
					modified |= _modify_website(entry)
					break
				case 'u':
					modified |= _modify_username(entry)
					break
				case 'p':
					modified |= _modify_password(pwd_manager, entry)
					break
				case 'd':
					modified |= _modify_description(entry)
					break
				case 't':
					modified |= _modify_totp(pwd_manager, entry)
					break
				case _:
					if is_backspace(key):
						return modified


def modify_master_password(
	vault_session	: VaultSession,
	pwd_manager		: PwdManager,
	settings		: Settings,
) -> bool:
	clear_screen()

	print("Enter your new master password or leave empty to go back.")
	pwd = get_input("New Password: ")

	if len(pwd) == 0:
		return False
	else:
		print(f"Change master password to {str_color(pwd, 'r')}? Y/n")

		key = poll_y_n_backspace()

		if key == "y":
			try:
				vault_session.modify_master_password(
					password=pwd,
					pwd_manager=pwd_manager,
					settings=settings
				)

			except FileNotFoundError as e:
				print(f"Master password update failed: Vault file path is incorrect: {e}")
				return False

			except PasswordRequirementsError as e:
				print(f"Master password update failed: Password does not satisfy the minimum requirements: Reason: {e.reason}")
				return False

			except KeyLengthError:
				print("Master password update failed: Key length is not as expected.")
				return False

			except KeyDerivationError:
				print("Master password update failed: Could not derive encryption key.")
				return False

			except OverflowError:
				print("Master password update failed: Vault is too large to encrypt.")
				return False

			except OSError as e:
				print(f"Master password update failed: {e}")
				return False

			print("Master password updated successfully.")

			sleep(1)
			return True

		return False

def save_changes(
	vault_session:	VaultSession,
	pwd_manager:	PwdManager,
	settings:		Settings,
) -> bool:
	try:
		vault_session.sync(pwd_manager, settings)
	except FileNotFoundError as e:
		print(f"Saving failed: Vault file path is incorrect: {e}")
		return False

	except KeyLengthError:
		print(f"Saving failed: Key length is not as expected.")
		return False

	except OverflowError:
		print("Saving failed: Vault is too large to encrypt.")
		return False

	except OSError as e:
		print(f"Saving failed: {e}")
		return False

	print("Changes saved.")
	sleep(1)
	return True

def handle_query(pwd_manager: PwdManager) -> list[Entry]:
	query = ""
	done = False

	original_list = pwd_manager.get_entry_list()
	ans = original_list

	clear_screen()

	while not done:
		clear_screen()

		_, output = display_list_str([entry.get_website_username_pair_string() for entry in ans])	# only shows the first 10 matches
		print(output)
		print_footer()
		print(f"Query: {query}")

		keystroke = get_key(lower=False)	# Don't convert everything to lower case for display accuracy
	
		query, decrement, done = _handle_keystroke(query, keystroke)

		if decrement:
			ans = filter_list(original_list, query)
		else:
			ans = filter_list(ans, query)
	
	return ans

def search_entries(pwd_manager: PwdManager) -> Entry | None:
	candidates = handle_query(pwd_manager)
	
	if len(candidates) == 0:
		return None

	index = 0

	while True:
		clear_screen()

		n = len(candidates)
		options = display_list([entry.get_website_username_pair_string() for entry in candidates], index)
		print_footer()

		main_str = format_prev_next_str(index, len=n)
		
		if len(main_str) != 0:
			print(f"Press {main_str}")

		ans = poll_for_with_backspace(options + ['p', 'n'])

		if ans in options:
			i = (10 * index) + int(ans)

			entry = candidates[i]

			print(entry.get_formatted_entry_string())

			return entry
		
		match ans:
			case "p":
				if index != 0:
					index -= 1
			case "n":
				if (index + 1) * 10 <= n:
					index += 1
			case _:
				return None

def grab_master_password(new=False) -> str:
	pwd = '-'
	pwd_conf = ''

	while pwd != pwd_conf:
		pwd = input_password("Enter master password: ")
		satisfies, reason = password_satisfies_explicit_conditions(pwd)

		while (new and not satisfies):
			display_password_rejection_reason(reason=reason, min_len=MIN_PWD_LENGTH)
			pwd = input_password("Enter master password: ")
			satisfies, reason = password_satisfies_explicit_conditions(pwd)

		if not new:
			break

		pwd_conf = input_password("Confirm master password: ")
	
	return pwd

def _modify_website(entry: Entry) -> bool:
	clear_screen()

	print(entry.get_formatted_entry_string())
	print("Input new website for this entry or leave empty to go back.")

	website = get_input("New website: ")

	if len(website) == 0:
		return False
	
	entry.set_website(website)

	return True

def _modify_username(entry: Entry) -> bool:
	clear_screen()

	print(entry.get_formatted_entry_string())
	print("Input new username for this entry or leave empty to go back.")

	username = get_input("New username: ")
	
	if len(username) == 0:
		return False
	
	entry.set_username(username)

	return True

def _modify_description(entry: Entry) -> bool:
	clear_screen()

	print(entry.get_formatted_entry_string())
	print("Input new description for this entry or leave empty to go back.")

	description = get_input("New description: ")

	if len(description) == 0:
		return False
	
	entry.set_description(description)

	return True

def _modify_password(pwd_manager: PwdManager, entry: Entry) -> bool:
	clear_screen()

	print(entry.get_formatted_entry_string())
	print("Input new password for this entry or leave empty to go back.")

	password = get_input("New password: ")

	if len(password) == 0:
		return False

	website = entry.get_website()
	username = entry.get_username()

	try:
		pwd_manager.set_password(website, username, password)
	except NoSuchEntryError:
		print("Could not set password, entry does not exist!")
		sleep(2)
		return False

	return True

def _modify_totp(pwd_manager: PwdManager, entry: Entry) -> bool:
	clear_screen()

	website = entry.get_website()
	username = entry.get_username()

	print(entry.get_formatted_entry_string())
	print("Input TOTP URI for this entry or leave empty to go back.")


	uri = get_input("TOTP URI: ")

	if len(uri) == 0:
		return False

	try:
		pwd_manager.set_totp_config_uri(website=website, username=username, uri=uri)
	except (NoSuchEntryError, TotpUriError) as e:
		if isinstance(e, NoSuchEntryError):
			print("Could not set TOTP, entry does not exist!")
		else:
			print("Could not set TOTP, URI is invalid!")
		sleep(2)
		return False

	return True

def _modify_special_char(
	settings: Settings
) -> bool:
	key = "special_chars"
	special_chars = settings.get_settings_value(key)
	assert isinstance(special_chars, str)

	print(f"Allowed characters: {''.join(SPECIAL_CHARS)}")
	print("Add/remove special characters to the input. Press [enter] to submit.")
	value = prompt_user(
		default=special_chars,
		allowed_chars=SPECIAL_CHARS,
		allow_dups=False
	)

	settings.set_settings_value(key, value)
	return True

def _modify_password_length(
	settings: Settings
) -> bool:
	key = "password_length"
	length = settings.get_settings_value(key)
	assert isinstance(length, int)

	print("Choose a length between 8 and 128 characters:")

	value = prompt_user(
		default=str(length),
		allowed_chars=DIGITS
	)

	if not value or not 8 <= int(value) <= 128:
		print("Invalid input")

		sleep(2)
		return False

	settings.set_settings_value(key, int(value))
	return True

def _toggle_setting(
	settings:	Settings,
	key:		str
):
	value = settings.get_settings_value(key)
	assert isinstance(value, bool)
	settings.set_settings_value(key, not value)
	return True

def _toggle_uppercase(
	settings: Settings
) -> bool:
	key = "use_uppercase"
	try:
		_toggle_setting(settings, key)
	except KeyError as e:
		print(f"Something went wrong: {e}")
		sleep(5)
		return False

	return True

def _toggle_digits(
	settings: Settings
) -> bool:
	key = "use_digits"
	try:
		_toggle_setting(settings, key)
	except KeyError as e:
		print(f"Something went wrong: {e}")
		sleep(5)
		return False

	return True

def _toggle_special_chars(
	settings: Settings
) -> bool:
	key = "use_special"
	try:
		_toggle_setting(settings, key)
	except KeyError as e:
		print(f"Something went wrong: {e}")
		sleep(5)
		return False

	return True

def _modify_timeout_duration(
	settings: Settings
) -> bool:
	key = "timeout_duration"
	timeout = settings.get_settings_value(key)
	assert isinstance(timeout, int)

	print("Choose a duration between 10 and 300 seconds:")

	value = prompt_user(
		default=str(timeout),
		allowed_chars=DIGITS
	)

	if not value or not 10 <= int(value) <= 300:
		print("Invalid input")
		sleep(2)
		return False

	settings.set_settings_value(key, int(value))
	return True


def gen_rand_password(pwd_manager: PwdManager) -> None:
	clear_screen()

	pwd = pwd_manager.generate_random_pwd()
	if safe_copy(pwd):
		print(f"Your random password {str_color(pwd, 'r')} was copied to clipboard!")
	else:
		print(f"Your random password is {str_color(pwd, 'r')}")

	print("Press any key to continue..")
	
	get_key()
	return


def double_check_deletion(message1: str, message2: str) -> bool:
	print(message1)
	if get_key() == "y":
		print(message2)
		if get_key() == "y":
			return True
		else:
			return False
	else:
		return False