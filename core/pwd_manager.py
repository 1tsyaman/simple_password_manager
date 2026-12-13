from __future__ import annotations
import random as rand
from pyotp import TOTP
from hashlib import sha1
from copy import copy, deepcopy
from collections.abc import Callable
from threading import RLock
from datetime import datetime

from core.encrypt import (
	encrypt_data,
	decrypt_data,
)
from core.entry import Entry
from core.totp import TOTP_Config
from core.types import config_t
from core.errors import (
	EntryExistsError,
	NoSuchEntryError,
	TotpUriError,
	TotpQRCodeError,
	InconsistentVaultState,
	VaultFormatError,
	ImageOpenError,
	QRDecodeError,
	log
)
from core.passwords import (
	password_satisfies_explicit_conditions,
	generate_random_password,
	LETTERS_LOWER,
	LETTERS_UPPER,
	DIGITS,
	SPECIAL_CHARS,
)
from core.constants import (
	PWD,
	TOTP_SECRET,
	TOTP_URI,
	PWD_LENGTH,
	LAST_OPENED,
)

class PwdManager:
	"""
		PwdManager.entries are a dictionary: 
			key = Entry, value=	{
									PWD:			pwd,
									TOTP_SECRET:	secret,
									TOTP_URI:		uri
								}
		PwdManager.sync_callback is a function that writes the encrypted version of the vault to file.
		PwdManager._key is the encryption/decryption key.
		PwdManager._salt is the salt used with the master pwd to create the encryption/decryption key.
		PwdManager._lock is the RLock that guards the private _key attribute (passed by VaultSession)
		PwdManager._totp is the TOTP object associated with this account
	"""
	def __init__(
		self,
		key				: bytes,
		salt			: bytes,
		sync_callback	: Callable[[dict[str, str]], None],
		lock			: RLock,	
	):
		self.entries		: dict[Entry, dict[str, str]]		= {}
		self.sync_callback	: Callable[[dict[str, str]], None]	= sync_callback
		self._key			: bytes								= key
		self._salt			: bytes								= salt
		self._lock			: RLock								= lock

		# Default config
		self.special_chars	: list[str]						= SPECIAL_CHARS
		self.pwd_length		: int							= PWD_LENGTH
		self.use_uppercase	: bool							= True
		self.use_digits		: bool							= True
		self.use_special	: bool							= True

####	Vault modifiers		####

	"""
		encrypts the PwdManager object and writes it into the vault file
		{
			"(website, username, description)": {
													PWD: 		password,
													TOTP_URI	uri
												}
		}

		@raises:
			- FileNotFoundError(path) [OSError]
			- KeyLengthError
			- OverflowError
			- OSError
	"""
	def encrypt(self: PwdManager) -> None:
		with self._lock:
			record = self.get_encrypted_vault()
			self.sync_callback(record)


	"""
		Returns a carbon copy of the current password manager (except for the lock)
	"""
	def get_snapshot(self) -> PwdManager:
		with self._lock:
			key		= self._key
			salt	= self._salt

		pwd_manager_copy = PwdManager(
			key=key,
			salt=salt,
			sync_callback=self.sync_callback,
			lock=RLock()
		)

		pwd_manager_copy.entries = deepcopy(self.entries)

		return pwd_manager_copy

	"""
		Assumes that self._lock is acquired
	"""
	def get_encrypted_vault(self) -> dict[str, str]:
		data = {}
		for entry in self.entries:
			last_opened = entry.get_last_opened()
			key = f"{entry.get_website()}, {entry.get_username()}, {entry.get_description()}"

			data[key] = {
				PWD				: self.entries[entry][PWD],
				TOTP_URI		: self.entries[entry][TOTP_URI],
				LAST_OPENED		: last_opened.isoformat()
									if last_opened is not None
									else None
			}

		return encrypt_data(
			data=data,
			key=self._key,
			salt=self._salt,
			associated_data=""
		)

	def set_pwd_gen_config(
		self,
		config: dict[str, config_t]
	):
		for key in config.keys():
			value = config[key]

			match key:
				case "special_chars":
					assert isinstance(value, str)
					self.special_chars = [char for char in value
														if char in SPECIAL_CHARS]
				case "password_length":
					assert isinstance(value, int)
					self.pwd_length = value
				case "use_uppercase":
					assert isinstance(value, bool)
					self.use_uppercase = value
				case "use_digits":
					assert isinstance(value, bool)
					self.use_digits = value
				case "use_special":
					assert isinstance(value, bool)
					self.use_special = value

	def set_key_salt_pair(
		self,
		key:	bytes,
		salt:	bytes
	):
		with self._lock:
			self._key	= key
			self._salt	= salt

	def generate_random_pwd(self):
		chars = self._get_char_list()

		return generate_random_password(
			chars=chars,
			password_length=self.pwd_length,
			use_digits=self.use_digits,
			use_uppercase=self.use_uppercase,
			use_special=self.use_special
		)

####	Entry modifiers		####

	"""
		Does not set totp config (should be done in a separate stage)

		@raises
			- EntryExistsError
	"""
	def add_entry(
		self		: PwdManager,
		website		: str,
		username	: str,
		password	: str,
		description	: str
	) -> None:
		self._add_entry(
			website=website,
			username=username,
			password=password,
			description=description,
			last_opened=Entry.now(),
		)

	"""
		@raises:
			- NoSuchEntryError
	"""
	def update_entry(
		self			: PwdManager,
		website			: str,
		username		: str,
		new_website		: str,
		new_username	: str,
		new_password	: str,
		new_description	: str,
	):
		entry = self.__get_entry_with_username_or_None(website, username)

		if entry is None:
			raise NoSuchEntryError

		entry.set_website(new_website)
		entry.set_username(new_username)
		entry.set_description(new_description)
		entry.update_last_opened()

		self.entries[entry][PWD] = new_password

	def remove_entry(
		self	: PwdManager,
		website	: str,
		username: str
	) -> None:
		entry = Entry.create_entry(
			website=website,
			username=username
		)

		reference = self._get_entry_reference_or_None(entry)

		if reference is not None:
			self.__remove_entry(reference)

####	Entry getters	####

	"""
		@raises:
			- IndexError
	"""
	def get_entry_by_index(
			self	: PwdManager,
			index	: int
	) -> Entry:
		return list(self.entries)[index]	# short-hand for list(self.entries.keys())

	def get_entry_list(self: PwdManager) -> list[Entry]:
		return [entry for entry in self.entries]

	def get_entries_by_website(
		self	: PwdManager,
		website	: str
	) -> list[Entry]:
		return [entry for entry in self.entries
					if entry.get_website() == website]

	def get_entries_by_username(
		self	: PwdManager,
		username: str
	) -> list[Entry]:
		return [entry for entry in self.entries
		  			if entry.get_username() == username]

	def get_entry_list_len(self: PwdManager) -> int:
		return len(self.entries)

	"""
		Returns a list of dictionaries
			{
				"website":		'website',
				"username":		'username',
				"description":	'description',
				"totp_config":	{
									"issuer":		'issuer',
									"account":		'account',
									"algorithm":	'algorithm',
									"digits":		digits,
									"period":		period"
								},
				"last_opened":	datetime.isoformat() | None
			}
		
		"totp_config" can be {} if there is no config set up
		"last_opened" can be None if not set
	"""
	def get_entries_as_json(self: PwdManager) -> list[dict]:
		return [entry.get_json()
					for entry in self.entries]

	def get_entry_as_json(
		self,
		website: str,
		username: str
	) -> dict:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			raise NoSuchEntryError

		return entry.get_json()


####	Entry attribute getters		####

	"""
		@raises:
			- NoSuchEntryError
	"""
	def get_password(
		self	: PwdManager,
		website	: str,
		username: str
	) -> str:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is not None:
			return self.entries[entry][PWD]

		raise NoSuchEntryError

	"""
		@raises:
			- NoSuchEntryError
			- EntryHasNoTotp
	"""
	def get_totp(
		self	: PwdManager,
		website	: str,
		username: str
	) -> tuple[str, int]:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			raise NoSuchEntryError

		totp_config = entry.get_totp_config()

		secret = self.entries[entry][TOTP_SECRET]

		totp_code = TOTP(
			s=secret,
			digits=totp_config.digits,
			digest=sha1,
			interval=totp_config.period
		).now()
		time_remaining = totp_config.seconds_remaining()

		return totp_code, time_remaining

	def get_last_opened(
		self	: PwdManager,
		website	: str,
		username: str,
	) -> datetime | None:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is not None:
			return entry.get_last_opened()

		raise NoSuchEntryError

	def get_website_and_username_string_list(self: PwdManager) -> list[str]:
		return [entry.get_website_username_pair_string() for entry in self.entries]

	def get_website_username_pair_list(
		self		: PwdManager,
		sorted_by	: Callable[[Entry], tuple] | None = None,
	) -> list[tuple[str, str]]:
		"""
			Args:
				sort_by: Optional key function that takes an Entry and returns
					a comparable value used to determine its sort order.
					If None, the original insertion order is preserved.
				
				Static sorting stategies are available as static methods of PwdManager.

			Returns:
				A list of (website, username) tuples.
		"""
		entries = self.get_entry_list()

		if sorted_by is not None:
			entries = sorted(entries, key=sorted_by)

		return [
			(entry.get_website(), entry.get_username())	for entry in entries
		]

	"""
		@raises:
			- NoSuchEntryError
	"""
	def get_password_and_description(
		self: PwdManager,
		website				: str,
		username			: str,
		update_last_opened	: bool = False,
	) -> dict[str, str]:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			raise NoSuchEntryError

		if update_last_opened:
			self._update_last_opened(entry)

		return {
			"password": 	self.get_password(
									website=website,
								  	username=username
							),
			"description":	entry.get_description()
		}

####	Entry attribute setters		####

	"""
		@raises:
			- NoSuchEntryError
	"""
	def set_password(
		self	: PwdManager,
		website	: str,
		username: str,
		password: str
	):
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			raise NoSuchEntryError

		self.entries[entry][PWD] = password


	"""
		@raises:
			- NoSuchEntryError
			- TotpQRCodeError
			- TotpUriError
	"""
	def set_totp_config_qr_code(
		self	: PwdManager,
		website	: str,
		username: str,
		qr_path	: str,
	):
		uri = self.get_uri_from_qr_code(qr_path)

		return self.set_totp_config_uri(
			website=website,
			username=username,
			uri=uri
		)

	"""
		@raises:
			- NoSuchEntryError
			- TotpUriError
	"""
	def set_totp_config_uri(
		self	: PwdManager,
		website	: str,
		username: str,
		uri		: str
	):
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			raise NoSuchEntryError

		config = TOTP_Config.from_uri(uri)

		totp_config, secret = config

		entry.set_totp_config(
			totp_config=totp_config
		)

		self.entries[entry][TOTP_SECRET]	= secret
		self.entries[entry][TOTP_URI]		= uri

	def update_last_opened(
		self		: PwdManager,
		website		: str,
		username	: str,
	) -> None:
		"""
			Raises:
				NoSuchEntryError
		"""
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		return self._update_last_opened(entry)

####	Boolean methods		####

	def has_totp(
		self: PwdManager,
		website: str,
		username: str
	) -> bool:
		entry = self.__get_entry_with_username_or_None(
			website=website,
			username=username
		)

		if entry is None:
			return False

		return entry.has_totp()

	def entry_exists(
		self: PwdManager,
		entry: Entry
	) -> bool:
		return self._get_entry_reference_or_None(entry) is not None

####	Private methods		####

	def _add_entry(
		self		: PwdManager,
		website		: str,
		username	: str,
		password	: str,
		description	: str,
		last_opened	: datetime | None
	) -> None:
		"""
		Used internally. Allows leaving last_opened as None.

		Raises:
			EntryExistsError
		"""
		entry = Entry.create_entry(
			website=website,
			username=username,
			description=description,
			last_opened=last_opened,
		)

		if not self.entry_exists(entry):
			return self.__add_pwd_to_entry(
				entry=entry,
				password=password
			)

		raise EntryExistsError

	def _update_last_opened(
		self	: PwdManager,
		entry	: Entry | None,
	) -> None:
		"""
		Raises:
			NoSuchEntryError:
		"""
		if entry is not None:
			return entry.update_last_opened()

		raise NoSuchEntryError

	def _get_char_list(self) -> list[str]:
		chars = copy(LETTERS_LOWER)
		if self.use_uppercase:
			chars.extend(LETTERS_UPPER)
		if self.use_digits:
			chars.extend(DIGITS)
		if self.use_special:
			chars.extend(self.special_chars)

		return chars

	def _pwd_satisfies_conditions(
		self,
		pwd: str,
	) -> tuple[bool, str]:
		return password_satisfies_explicit_conditions(
			password=pwd,
			password_length=self.pwd_length,
			use_digits=self.use_digits,
			use_uppercase=self.use_uppercase,
			use_special=self.use_special,
			special_chars=self.special_chars
		)

	def __remove_entry(self: PwdManager, entry: Entry) -> None:
		self.entries.pop(entry)

	def __get_entry_with_username_or_None(
		self	: PwdManager,
		website	: str,
		username: str
	) -> Entry | None:
		entry = Entry.create_entry(
			website=website,
			username=username
		)

		for e in self.entries:
			if e.is_equal(entry):
				return e

		return None

	def _get_entry_reference_or_None(
		self	: PwdManager,
		entry	: Entry
	) -> Entry | None:
		for e in self.entries:
			if e.is_equal(entry):
				return e

		return None

	"""
		Assumes entry does not exist in the list (simply overrides the value otherwise)
	"""
	def __add_pwd_to_entry(
		self: PwdManager,
		entry: Entry,
		password: str
	) -> None:
		self.entries[entry] = {
			PWD: 			password,
			TOTP_SECRET: 	"",
			TOTP_URI:		""
		}

####	Statics		####

	"""
		@raises:
			- TotpQRCodeError
	"""
	@staticmethod
	def get_uri_from_qr_code(image_path: str) -> str:
		from storage.qr_reader import read_qr_code
		try:
			return read_qr_code(image_path)
		except (ImageOpenError, QRDecodeError):
			raise TotpQRCodeError

	"""
		@raises:
			- TotpQRCodeError
			- TotpUriError
	"""
	@staticmethod
	def get_totp_uri_and_preview_from_qr_code(image_path: str) -> tuple[str, str]:
		uri = PwdManager.get_uri_from_qr_code(image_path)
		preview = PwdManager.get_totp_preview_from_uri(uri)

		return uri, preview

	"""
		@raises:
			- TotpUriError
	"""
	@staticmethod
	def get_totp_preview_from_uri(uri: str) -> str:
		config = TOTP_Config.from_uri(uri)

		totp_config, secret = config

		totp_code = TOTP(
			s=secret,
			digits=totp_config.digits,
			digest=sha1,
			interval=totp_config.period
		).now()

		return f"{totp_code[:3]} {totp_code[3:6]}"

	@staticmethod
	def sort_alphabetically(entry: Entry) -> tuple[str, str]:
		"""
			Sorting key for case-insensitive alphabetical ordering
			by website, then by username.
		"""
		return (
			entry.get_website().casefold(),
			entry.get_username().casefold()
		)

	@staticmethod
	def sort_by_last_opened(entry: Entry) -> tuple[bool, float, str, str]:
		"""
			Sorting key for ordering entries by most recently opened first.

			Entries without a timestamp are placed last.
			Entries with equal or missing timestamps are ordered
			alphabetically by website, then by username (case-insensitive).
		"""
		last_opened = entry.get_last_opened()

		return (
			last_opened is None,
			-last_opened.timestamp() if last_opened is not None else 0.0,
			*PwdManager.sort_alphabetically(entry)
		)

	"""
		decrypted_data has the following form:
		{
			"website, username, description": {
								PWD: 		"password",
								TOTP_URI: 	"valid_uri",
								last_opened: datetime.isoformat()
							  },
			.
			.
			.
		}
	"""

	"""
		@raises:
			- FileNotFoundError(path) [OSError]
			- KeyLengthError
			- VaultFormatError
			- CorruptedVaultError
			- InconsistentVaultState
			- OSError
	"""
	@staticmethod
	def from_encrypted_file_key(
		vault			: dict[str, str],
		key				: bytes,
		salt			: bytes,
		sync_callback	: Callable[[dict[str, str]], None],
		lock			: RLock,
	) -> PwdManager:
		pwd_manager = PwdManager(
			key=key,
			salt=salt,
			sync_callback=sync_callback,
			lock=lock
		)

		data = decrypt_data(
			key=key,
			record=vault
		)

		if not PwdManager._has_correct_format(data):
			raise VaultFormatError

		for tup in data:
			website, username, description = (
				value.strip()
					for value in tup.split(",", 2)
			)

			last_opened = data[tup].get(LAST_OPENED, None)

			try:
				pwd_manager._add_entry(
					website=website,
					username=username,
					description=description,
					password=data[tup][PWD],
					last_opened=datetime.fromisoformat(last_opened)
									if last_opened is not None
									else None,
				)

			except EntryExistsError:
				# Fallback to avoid data loss
				while True:
					random = rand.randint(1, 1000)
					website = website + f"_dup_{random}"
					try:
						pwd_manager.add_entry(
							website=website,
							username=username,
							description=description,
							password=data[tup][PWD]
						)
						break
					except EntryExistsError:
						continue

			uri = data[tup][TOTP_URI]

			if len(uri) > 0:
				try:
					pwd_manager.set_totp_config_uri(
						website=website,
						username=username,
						uri=uri
					)
				except (NoSuchEntryError, TotpUriError):
					log(
						message=f"Failed while setting up TOTP config"
					)
					raise InconsistentVaultState

		return pwd_manager

	"""
		creates a PwdManager object and initializes the vault file
		@raises:
			- FileNotFoundError(path) [OSError]
			- KeyLengthError
			- OSError
	"""
	@staticmethod
	def pwd_manager_from_key(
		key				: bytes,
		salt			: bytes,
		sync_callback	: Callable[[dict[str, str]], None],
		lock			: RLock,
	) -> PwdManager:
		pwd_manager = PwdManager(
			key=key,
			salt=salt,
			sync_callback=sync_callback,
			lock=lock
		)

		pwd_manager.encrypt()
		return pwd_manager

####	Private statics		####

	@staticmethod
	def _has_correct_format(data: object) -> bool:
		return 	isinstance(data, dict) 	\
			and all(
					isinstance(key, str)
					and len(key.split(",", 2)) == 3
					and isinstance(value, dict)
					and isinstance(value.get(PWD), str)
					and isinstance(value.get(TOTP_URI), str)
						for key, value in data.items()
				)