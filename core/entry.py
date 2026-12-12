from __future__ import annotations
from datetime import (
	datetime,
	timezone
)
from core.totp import TOTP_Config
from core.errors import (
	EntryHasNoTotp,
	InvalidEntryJSON
)

class Entry:
	def __init__(self):
		self.website		: str					= ""
		self.username		: str       			= ""
		self.description	: str       			= ""
		self.totp_config	: TOTP_Config | None	= None
		self._last_opened	: datetime | None		= None 

# Properties

	@property
	def last_opened(self) -> datetime | None:
		return self._last_opened

	@last_opened.setter
	def last_opened(
		self	: Entry,
		value	: datetime | None
	) -> None:
		if value is not None:
			if value.tzinfo is None or value.utcoffset() is None:
				# timestamp not timezone-aware
				raise ValueError("Expected a timezone-aware datetime")

		self._last_opened = value

####	Getters		####

	def get_website(self: Entry) -> str:
		return self.website

	def get_username(self: Entry) -> str:
		return self.username

	def get_description(self: Entry) -> str:
		return self.description

	"""
		@raises:
			- EntryHasNoTotp
	"""
	def get_totp_config(self: Entry) -> TOTP_Config:
		if self.totp_config is not None:
			return self.totp_config

		raise EntryHasNoTotp

	def get_last_opened(self: Entry) -> datetime | None:
		return self._last_opened

####	Setters		####

	def set_website(
		self: Entry,
		website: str
	):
		self.website = website
	
	def set_username(
		self: Entry,
		username: str
	):
		self.username = username
	
	def set_description(
		self: Entry,
		description: str
	):
		self.description = description
	
	def set_totp_config(
		self: Entry,
		totp_config: TOTP_Config | None
	):
		self.totp_config = totp_config

	def update_last_opened(self: Entry) -> None:
		"""
		Updates last opened to right now (in UTC)
		"""
		self._last_opened = self.now()

####	Boolean methods		####

	def has_totp(self: Entry) -> bool:
		return self.totp_config is not None

	"""
		This function ignores the description
	"""
	def is_equal(
		self: Entry,
		other: Entry
	) -> bool:
		return self.website.strip().lower() == other.website.strip().lower() \
			and self.username.strip().lower() == other.username.strip().lower()

####	Formating methods		####

	"""
		returns a string "('website', 'username')"
	"""
	def get_website_username_pair_string(self: Entry) -> str:
		return f"({self.website}, {self.username})"

	"""
		returns a string
			"
				Website: 'website'
				Username: 'username'
				Description: 'description'
			"
	"""
	def get_formatted_entry_string(self: Entry) -> str:
		return	f"Website: {self.website}\n"		\
			+	f"Username: {self.username}\n"		\
			+	f"Description: {self.description}"

	def get_json(self: Entry):
		"""
			Returns:
				Serialized json dictionary
		"""
		obj = {
			"website":		self.website,
			"username":		self.username,
			"description":	self.description,
			"totp_config":	self.totp_config.to_json()
								if self.totp_config is not None
								else {},
			"last_opened":	self._last_opened.isoformat()
								if self._last_opened is not None
								else None
		}

		return obj

#### 	Statics		####

	@staticmethod
	def create_entry(
		website		: str,
		username	: str,
		description	: str = "",
		totp_config	: TOTP_Config | None = None,
		last_opened	: datetime | None = None,
	):
		entry = Entry()

		entry.website		= website
		entry.username		= username
		entry.description	= description
		entry.totp_config	= totp_config
		entry._last_opened	= last_opened

		return entry

	"""
		entry: {
			"website":		"Facebook",
			"username":		"sample_user",
			"description":	"sample_desc",
			"totp_config":	{
								"issuer":		'issuer',
								"account":		'account',
								"algorithm":	'algorithm',
								"digits":		digits,
								"period":		period"
							},
			"last_opened":	"2026-12-12T22:13:45.116854+00:00"	// ISO format
		}

		"totp_config" is {} if no TOTP config available
		"last_opened" is None if not set
	"""
	@staticmethod
	def from_json(entry: dict) -> Entry:
		raise NotImplementedError("Update the implementation (to the docstring specification)")

		try:
			website		= entry["website"]
			username	= entry["username"]
			description	= entry["description"]

			if not all(
				isinstance(value, str)
					for value in [website, username, description]
			):
				raise InvalidEntryJSON

			return Entry.create_entry(
				website=website,
				username=username,
			    description=description
			)

		except (KeyError, TypeError):
			raise InvalidEntryJSON

	@staticmethod
	def now() -> datetime:
		return datetime.now(timezone.utc)