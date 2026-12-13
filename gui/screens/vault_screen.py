import random as rand

from threading import Thread, RLock, Lock
from typing import TYPE_CHECKING, Any

from kivy.clock import Clock
from kivy.utils import platform
from kivy.uix.widget import Widget

from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.dialog import MDDialog

from gui.dialogs.yes_no_dialog import YesNoDialog
from gui.dialogs.vault_screen.new_account_dialog import NewAccountDialog
from gui.dialogs.vault_screen.account_details_dialog import AccountDetailsDialog
from gui.dialogs.vault_screen.change_password_dialog import ChangePasswordDialog
from gui.widgets.vault_screen.account_list import AccountEntry, AccountList
from gui.widgets.vault_screen.vault_context_menu import VaultContextMenu
from gui.widgets.vault_screen.export_picker import ExportFilePicker
from gui.dialogs.vault_screen.rename_vault_dialog import RenameVaultDialog
from gui.widgets.vault_screen.search_bar import SearchBar
from gui.widgets.welcome_screen.import_picker import ImportFilePicker
from gui.widgets.labels import NoAccountsLabel
from gui.widgets.plus_button import PlusButton
from gui.widgets.input_field import PasswordInputField
from gui.utils.clipboard import copy_text

from core.vault_loader import VaultSession
from core.pwd_manager import PwdManager
from core.settings import Settings
from core.errors import (
	EntryExistsError,
	KeyLengthError,
	NoSuchEntryError,
	EntryHasNoTotp,
	TotpQRCodeError,
	TotpUriError,
	PasswordRequirementsError,
	KeyDerivationError,
	log
)

import storage.io as io
from storage.qr_reader import read_qr_code_from_camera


BATCH_SIZE = 100

# to avoid cicular import issues
if TYPE_CHECKING:
	from gui.screens.screen_manager import AppScreenManager
	from gui.main import SimplePasswordManagerApp

class VaultScreen(MDScreen):
	vault_session	: VaultSession	# Set by screen_manager
	settings		: Settings		# Set by screen_manager
	pwd_manager		: PwdManager 	# Set by screen_manager
	def __init__(
		self,
		app				: "SimplePasswordManagerApp",
		app_data_path	: str,
		phone_screen	: MDScreen,
		screen_manager	: "AppScreenManager",	# forward reference for type checking
		vault_lock		: Lock,
		*args,
		**kwargs
	):
		self.app			= app
		self.app_data_path	= app_data_path
		self.phone_screen	= phone_screen
		self.screen_manager	= screen_manager
		self.vault_name		= ""

		self.main_container = MDBoxLayout()		# contains the account_list widget

		self.vault_lock = vault_lock

		"""
			Guards self.sync_pwd_manager() calls
			- Prevents two sync threads from creating an inconsistent vault state
			- RLock works here because different worker threads cannot acquire it concurrecntly, however,
				it allows the same thread to acquire it twice
		"""
		self.sync_lock = RLock()

		"""
			Locking mechanism to prevent changes made while an asynchronous
				sync thread is already running from being ignored
			
			- Whenever changes are made: Acquire lock -> self.change_version += 1
			- Sync thread aquires lock	-> stores the version -> actually syncs
										-> acquires the lock again
										-> only sets self.synced_verion = self.change_verion
											if the change version did not change during this sync operation
											since otherwise another sync thread has been queued.
		"""
		self.change_lock = Lock()
		self.change_version = 0
		self.synced_version = 0

		super().__init__(
			name="vault",
			md_bg_color=self.app.theme_cls.secondaryContainerColor,
			*args,
			**kwargs
		)

		self.add_widget(
			self.main_container
		)

		# Add floating action button '+'
		self.add_widget(
			PlusButton(
				callback=self.show_add_account_dialog
			)
		)


	def on_pre_enter(self, *args):
		self.refresh()

	"""
		Called on pre_enter
	"""
	def refresh(self):
		# Apply theme
		other_settings = self.settings.get_other_config()

		self.app.apply_theme(other_settings["theme"])

		search_bar = SearchBar(
			view_root=self.phone_screen,
			search_function=self.search_accounts,
			search_text="Search accounts...",
			leading_button_icon="arrow-left",
			leading_button_callback=self.screen_manager.back_to_welcome_screen,
			trailing_button_icon="dots-vertical",
			trailing_button_callback=self.show_vault_context_menu,
		)

		self.screen_manager.switch_top_bar(
			search_bar,
			padding="2dp"
		)

		self.force_exit_vault = False

		dialog: MDDialog | None = self.login_dialog
		self.load_accounts(dialog=dialog)

	def on_back(self):
		self.screen_manager.back_to_welcome_screen()

	def on_leave(self, *args):
		self.clear()

	"""
		Called on leave
	"""
	def clear(self):
		# Cancel loading if we quit while loading wasn't finished
		if hasattr(self, "account_load_event"):
			self.account_load_event.cancel()

		self.main_container.clear_widgets()
		self.main_container.add_widget(NoAccountsLabel())

	def load_accounts(
		self,
		dialog: MDDialog | None
	):
		self.account_list_widget : AccountList = AccountList()

		accounts = self.pwd_manager.get_website_username_pair_list(
			sorted_by=PwdManager.sort_by_last_opened
		)
		self.number_accounts = len(accounts)	# store number of accounts
		self.account_iterator = iter(accounts)	# create an iterator

		self.account_list = self.pwd_manager.get_entries_as_json()	# used for search

		# Case: No accounts to load
		if self.number_accounts == 0:
			self.main_container.clear_widgets()
			self.main_container.add_widget(NoAccountsLabel())

			if dialog is not None:
				dialog.dismiss()
			return

		# Otherwise, load accounts in batches to keep UI responsive
		"""
			Function signature:
				Clock.schedule_interval(self, callback(self, dt: float) -> bool, intervall in sec)
		"""
		self._load_account_batch(dialog=dialog, first_batch=True)

	def _load_account_batch(
			self,
			dialog: MDDialog | None = None,	# is only needed for the first batch
			first_batch: bool = False
		) -> bool:
		batch_size = min(BATCH_SIZE, self.number_accounts)
		done = False

		# Add accounts in batches of 10
		for _ in range(batch_size):
			try:
				website, username = next(self.account_iterator)

			# Whenever we're done
			except StopIteration:
				done = True
				break

			self.account_list_widget.add_account(
				website=website,
				username=username,
				on_click_callback=self.show_account_details_dialog
			)

		# only switch the screen *once*, after one batch is added
		if first_batch:
			self.main_container.clear_widgets()
			self.main_container.add_widget(self.account_list_widget)

			if dialog is not None:
				dialog.dismiss()

			# stop loading while transitioning screens
			return False

		# if done = True, we return False -> don't schedule again
		return not done	

	def on_enter(self, *args):
		self.resume_loading_accounts()

	"""
		Called on enter: Resumes loading the entries after screen has loaded
	"""
	def resume_loading_accounts(self):
		if self.number_accounts != 0:
			self.account_load_event =	Clock.schedule_interval(
											lambda _: self._load_account_batch(),
											0
										)

	def show_add_account_dialog(self):
		NewAccountDialog(
			add_account_callback=self.add_account,
			random_pwd_callback=self.generate_and_copy_random_password
		).open()

	"""
		Adds the account and starts an *asynchronous* thread to sync vault
	"""
	def add_account(
			self,
			dialog: NewAccountDialog,
			website: str,
			username: str,
			password: str,
			description: str
		):
		try:
			# Lock the pwd_manager before modifying it
			with self.vault_lock:
				self.pwd_manager.add_entry(
					website=website,
					username=username,
					password=password,
					description=description
				)
		except EntryExistsError:
			username_field = dialog.username_field
			error_widget = username_field.error_widget

			error_widget.text = "website/username combination already exists"
			username_field.error = True
			return

		self.account_list_widget.add_account(
			website=website,
			username=username,
			on_click_callback=self.show_account_details_dialog
		)

		# Update the internal account list
		self.account_list.append(
			self.pwd_manager.get_entry_as_json(
				website=website,
				username=username
			)
		)

		if self.number_accounts == 0:
			self.main_container.clear_widgets()
			self.main_container.add_widget(self.account_list_widget)

		self.increment_change_version()


		Thread(
			target=self.sync_vault,
			kwargs={"on_exit": False},
			daemon=False	# daemon=False -> program will not exit until thread returns
		).start()

		dialog.dismiss()

	def show_account_details_dialog(self, instance: AccountEntry):
		website = instance.website
		username = instance.username

		try:
			password_desc = self.pwd_manager.get_password_and_description(
				website=website,
				username=username,
				update_last_opened=True,
			)

			# Persist last_opened change
			self.increment_change_version()

			# TODO: whenever we refactor the code, make this change sync only on exit.
			Thread(
				target=self.sync_vault,
				kwargs={"on_exit": False},
				daemon=False	# daemon=False -> program will not exit until thread returns
			).start()

		except NoSuchEntryError:
			self.screen_manager.show_error_dialog(
				error_title="Error",
				error_message="Something went wrong, the selected entry does not exist"
			)
			return

		password = password_desc["password"]
		description = password_desc["description"]

		kwargs = {
			"website":				website,
			"username":				username,
			"password":				password,
			"description":			description,
			"copy_callback":		copy_text,
			"totp_qr_callback":		self.show_qr_code_dialog,
			"modify_callback":		self.modify_account_details,
			"delete_callback":		self.delete_account,
			"account_entry":		instance,
			"totp_callback":		self.pwd_manager.get_totp,
		}

		try:
			totp_code, time_remaining = self.pwd_manager.get_totp(website, username)

			kwargs["totp_code"]				= totp_code
			kwargs["totp_time_remaining"]	= time_remaining

		except NoSuchEntryError:
			self.screen_manager.show_error_dialog(
				error_title="Error: Inconsistent internal state",
				error_message="Selected entry does not exist",
			)
			return
		except EntryHasNoTotp:
			pass	# No TOTP, no problem

		AccountDetailsDialog(
			**kwargs
		).open()

		# Update view
		self.account_list_widget.update_last_opened(
			website=website,
			username=username
		)

	"""
		Updates the internal state and starts an *asynchronous* thread to sync vault
	"""
	def modify_account_details(
		self,
		website			: str,
		username		: str,
		new_website		: str,
		new_username	: str,
		new_password	: str,
		new_description	: str,
		new_totp_uri	: str | None,
	) -> bool:
		try:
			with self.vault_lock:
				self.pwd_manager.update_entry(
					website=website,
					username=username,
					new_website=new_website,
					new_username=new_username,
					new_password=new_password,
					new_description=new_description
				)

				if new_totp_uri is not None:
					self.pwd_manager.set_totp_config_uri(
						website=new_website,
						username=new_username,
						uri=new_totp_uri
					)

		except (NoSuchEntryError, EntryExistsError, TotpUriError) as e:
			if isinstance(e, NoSuchEntryError):
				message = "Vault state is inconsistent: Modified entry does not exist!"
			elif isinstance(e, EntryExistsError):
				message = "Website/username combination already exists"
			else:
				message = "Failed to set up TOTP"

			self.screen_manager.show_error_dialog(
				error_title="Error: Changes not saved",
				error_message=message
			)
			return False

		self.account_list_widget.update_account(
			old_website=website,
			old_username=username,
			new_website=new_website,
			new_username=new_username
		)

		# Update the internal account list
		for entry in self.account_list:
			if entry["website"] == website and	entry["username"] == username:
				entry["website"]		= new_website
				entry["username"]		= new_username
				entry["description"]	= new_description

		self.increment_change_version()


		Thread(
			target=self.sync_vault,
			kwargs={"on_exit": False},
			daemon=False	# daemon=False -> program will not exit until thread returns
		).start()

		return True

	"""
		Deletes the account and starts an *asynchronous* thread to sync vault
	"""
	def delete_account(
		self,
		website: str,
		username: str,
		account_entry: AccountEntry,
	):
		with self.vault_lock:
			self.pwd_manager.remove_entry(
				website=website,
				username=username
			)

		self.account_list_widget.remove_account(
				website=website,
				username=username
		)

		# Update the internal account list
		for index, entry in enumerate(self.account_list):
			if 	entry["website"] == website and	entry["username"] == username:
				self.account_list.pop(index)

		self.increment_change_version()

		Thread(
			target=self.sync_vault,
			kwargs={"on_exit": False},
			daemon=False	# daemon=False -> program will not exit until thread returns
		).start()

	def search_accounts(
		self,
		query: str
	) -> list[dict[str, Any]]:
		candidates = []
		keywords = query.lower().split()

		for entry in self.account_list:
			if all(
				any(keyword in str(value).lower() for value in entry.values())
				for keyword in keywords
			):
				candidates.append(entry)

		return [
			{
				"viewclass": "AccountEntry",
				"website": entry["website"],
				"username": entry["username"],
				"on_click_callback": self.show_account_details_dialog,
				"callback": None
			}
			for entry in candidates
		]

	def rename_vault(
		self,
		old_name: str,
		new_name: str
	):
		try:
			with self.sync_lock:
				io.rename_vault(
					path=self.app_data_path,
					vault_name=old_name,
					new_vault_name=new_name
				)

				# Keep the active session consistent with the renamed file
				self.vault_name = new_name
				self.vault_session.set_vault_name(new_name)

			self.refresh()

		except (
			FileNotFoundError,
			FileExistsError,
			OSError,
		) as e:
			log(
				message=f"Something went wrong while renaming vault {old_name}.",
				error=e
			)

			self.screen_manager.show_error_dialog(
				error_title="Rename Error:",
				error_message="Failed to rename vault, check log"
			)

	def change_vault_password(
		self,
		dialog: ChangePasswordDialog,
		password: str,
		conf_password: str
	):
		password_field			: PasswordInputField = dialog.password_field
		confirm_password_field	: PasswordInputField = dialog.confirm_password_field

		if password != conf_password:
			confirm_password_field.error_widget.text = "Password does not match"
			confirm_password_field.error = True
			return

		try:
			with self.sync_lock:
				self.vault_session.modify_master_password(
					password=password,
					pwd_manager=self.pwd_manager,
					settings=self.settings
				)

			dialog.dismiss()

		except PasswordRequirementsError as e:
			password_field.error_widget.text = f"Password {e.reason}"
			password_field.error = True
		except KeyLengthError:
			password_field.error_widget.text = "Password did not produce correct key length, contact developer"
			password_field.error = True
		except KeyDerivationError:
			password_field.error_widget.text = "Key derivation failed."
			password_field.error = True
		except (OverflowError, OSError) as e:
			if isinstance(e, OverflowError):
				message = "Encryption failed"
			else:
				message = "Something went wrong, check log"

			self.screen_manager.show_error_dialog(
				error_title="Error:",
				error_message=message
			)

			log(
				message="Something went wrong while changing vault password",
				error=e
			)

	def delete_vault(self):
		try:
			# Wait for old syncs to finish, since we don't store sync thread references
			with self.sync_lock:
				io.delete_vault_for_gui(
					app_data_path=self.app_data_path,
					vault_name=self.vault_name
				)

				# Prevent already queued sync threads from recreating the deleted vault
				with self.change_lock:
					self.synced_version = self.change_version

			self.on_back()

		except OSError as e:
			self.screen_manager.show_error_dialog(
				error_title="Deletion Error:",
				error_message=f"Could not delete the vault {self.vault_name}, check log"
			)

			log(
				message=f"Something went wrong while deleting vault {self.vault_name}.",
				error=e
			)


	"""
		Creates a snapshot of the current state of self.pwd_manager and encrypts it.
			- Acquires self.sync_lock.
	"""
	def sync_vault(
		self,
		on_exit: bool = False,
		error_dialog: bool = True,
	) -> bool:
		with self.sync_lock:

			with self.change_lock:
				if self.change_version == self.synced_version:
					return True

				version = self.change_version

			try:
				with self.vault_lock:
					pwd_manager_copy	= self.pwd_manager.get_snapshot()
					settings_copy		= self.settings.get_snapshot()

				self.vault_session.sync(pwd_manager_copy, settings_copy)

				# Update the synced version
				with self.change_lock:
					self.synced_version = version

				return True

			except FileNotFoundError as e:
				reason = "Vault file does not exist"
			except KeyLengthError:
				reason = "Password did not produce correct key length, contact developer"
			except OverflowError:
				reason = "Encryption failed"
			except OSError as e:
				reason = "Something went wrong, check log"
				log(
					message=reason,
					error=e
				)

			# Only show error dialog if requested
			if not error_dialog:
				return False

			kwargs = {
						"error_title": "Error: Changes not saved",
						"error_message": reason,
						"first_button_label": "Dismiss",
						"first_button_callback": lambda dialog: dialog.dismiss(),
					}

		if on_exit:
			kwargs["second_button_label"]		= "Exit anyways"
			kwargs["second_button_callback"]	= self.screen_manager.force_exist_vault_screen

		# because UI work should only happen on the main thread
		Clock.schedule_once(
			lambda _: self.screen_manager.show_error_dialog(**kwargs),
			0
		)
		return False

	def show_vault_context_menu(
		self,
		button: Widget,
		*args
	):
		VaultContextMenu(
			settings_callback=lambda: self.screen_manager.switch_screen(
											"settings",
											vault_name=self.vault_name,
											pwd_manager=self.pwd_manager,
											settings=self.settings
									),
			export_callback=lambda: self.show_export_vault_dialog(),
			rename_callback=lambda: self.show_rename_vault_dialog(),
			change_password_callback=lambda: self.show_change_master_password_dialog(),
			delete_callback=lambda: self.show_delete_vault_dialog(),
			caller=button
		).open()

	def show_rename_vault_dialog(self):
		vault_name = self.vault_name

		RenameVaultDialog(
			vault_name=vault_name,
			rename_callback=self.rename_vault
		).open()

	def show_export_vault_dialog(self):
		ExportFilePicker(
			app_data_path=self.app_data_path,
			vault_name=self.vault_name,
			sync_lock=self.sync_lock,
			sync_callback=self.sync_vault
		).open()

	def show_delete_vault_dialog(self):
		vault_name = self.vault_name
		YesNoDialog(
			headline=f"Delete {vault_name}?",
			message="This action cannot be undone.",
			yes_callback=self.delete_vault,
		).open()

	def show_qr_code_dialog(
		self,
		details_dialog	: AccountDetailsDialog,
	):
		if platform == "android":
			message		= "Scan the setup QR Code."
			yes_label	= "Scan"
		else:
			message		= "Select a picture of the setup QR Code."
			yes_label	= "Select"

		YesNoDialog(
			headline="Setup TOTP:",
			message=message,
			yes_callback=lambda *_:self.open_qr_code_importer(details_dialog),
			yes_text=yes_label,
			no_text="Dismiss",
			red_option="",
			icon="qrcode" 
		).open()

	def show_change_master_password_dialog(self):
		ChangePasswordDialog(
			change_password_callback=self.change_vault_password
		).open()

	def open_qr_code_importer(
		self,
		details_dialog: AccountDetailsDialog,
	):
		if platform == "android":
			# The external camera temporarily backgrounds the app.
			self.app.disable_lockdown()
			read_qr_code_from_camera(
				callback=lambda uri: Clock.schedule_once(
					lambda _: self._process_qr_code_uri(
						uri=uri,
						details_dialog=details_dialog
					)
				)
			)

			return

		random = rand.randint(1, 1000)
		prefix = f"QR_CODE_{random}"

		ImportFilePicker(
			app_data_path=self.app_data_path,
			on_finish_callback=lambda *_: self._process_qr_code_picture(
				prefix=prefix,
				details_dialog=details_dialog
			),
			type="picture",
			image_prefix=prefix
		).open()

	def increment_change_version(self):
		with self.change_lock:
			self.change_version += 1

	def generate_and_copy_random_password(self):
		password = self.pwd_manager.generate_random_pwd()
		copy_text(password)

		return password

	"""
		Assumes that there is a single picture
			in our private app data
	"""
	def _process_qr_code_picture(
		self,
		prefix: str,
		details_dialog: AccountDetailsDialog,
	):
		try:
			path = io.get_unique_image_path_with_prefix(
				dir=self.app_data_path,
				image_prefix=prefix
			)
		except FileNotFoundError:
			self.screen_manager.show_error_dialog(
				error_title="Import Error",
				error_message="Could not find the selected image"
			)

			return

		try:
			uri, preview = self.pwd_manager.get_totp_uri_and_preview_from_qr_code(path)
		except (TotpQRCodeError ,TotpUriError) as e:
			if isinstance(e, TotpQRCodeError):
				message = "Failed to find (or decode) the QR code in the selected image"
			else:
				message = "QR code does not encode a valid TOTP config URI"

			self.screen_manager.show_error_dialog(
				error_title="TOTP Error",
				error_message=message
			)

			return
		finally:
			# Delete the imported image (clean up)
			try:
				io.delete_file(path)
			except OSError:
				self.screen_manager.show_error_dialog(
					error_title="Clean Up Error",
					error_message="Could not delete copied QR code image"
				)

		details_dialog.set_totp_preview_uri(uri, preview)

	def _process_qr_code_uri(
		self,
		uri: str,
		details_dialog: AccountDetailsDialog,
	):
		try:
			preview = self.pwd_manager.get_totp_preview_from_uri(uri)
		except TotpUriError:
			self.screen_manager.show_error_dialog(
				error_title="TOTP Error",
				error_message="QR code does not encode a valid TOTP config URI"
			)

			return

		details_dialog.set_totp_preview_uri(uri, preview)