from typing import TYPE_CHECKING
from threading import Lock

from kivymd.uix.widget import Widget
from kivymd.uix.dialog import MDDialog
from kivymd.uix.screen import MDScreen
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.transition import MDSharedAxisTransition
from kivymd.uix.boxlayout import MDBoxLayout

from gui.screens.welcome_screen import WelcomeScreen
from gui.screens.vault_screen import VaultScreen
from gui.screens.settings_screen import SettingsScreen
from gui.dialogs.selection_screen.login_dialog import LoginDialog
from gui.dialogs.selection_screen.new_vault_dialog import NewVaultDialog
from gui.dialogs.error_dialog import ErrorDialog
from gui.widgets.input_field import PasswordInputField
from gui.widgets.vault_screen.search_bar import SearchBar

from core.password_manager.pwd_manager import PwdManager
from core.settings.settings import Settings
from core.vault_session import VaultSession
from core.etc.errors import (
	PasswordError,
	KeyLengthError,
	KeyDerivationError,
	VaultFormatError,
	CorruptedVaultError,
	NoVaultFileError,
	InvalidVaultFile,
	SettingsFieldModifiedError,
	MetadataFieldModifiedError,
	SettingsLoadError,
	log
)

import storage.io as io
import storage.paths as paths

if TYPE_CHECKING:
	from gui.main import SimplePasswordManagerApp

class AppScreenManager(MDScreenManager):
	def __init__(
		self,
		app: "SimplePasswordManagerApp",
		app_name: str,
		phone_screen: MDScreen,
		top_container: MDBoxLayout,
		*args,
		**kwargs
	):
		self.app_name = app_name
		self.app = app
		self.app_data_path = str(paths.get_app_data_path())
		self.top_container = top_container

		"""
			Guards pwd_manager and settings objects from being modified concurrently
				- Used by self.vault_screen.sync_vault to create a sound copy of the 
					password manager and settings objects for encryption
		"""
		self.vault_lock = Lock()

		self.welcome_screen = WelcomeScreen(
			app_data_path=self.app_data_path,
			app_name=self.app_name,
			screen_manager=self
		)
		self.vault_screen = VaultScreen(
			app=app,
			app_data_path=self.app_data_path,
			phone_screen=phone_screen,
			screen_manager=self,
			vault_lock=self.vault_lock
		)
		self.settings_screen = SettingsScreen(
			app_data_path=self.app_data_path,
			screen_manager=self,
			app=self.app,
			vault_lock=self.vault_lock
		)

		# Signal that this is the first time we queue the selection screen
		self.welcome_screen.prompt_login = True

		"""
			This flag is set only when a vault is imported
			After a vault is imported, welcome_screen.refresh is called and
				welcome_screen.prompt_login is set -> if self.create_settings
				is also set, the current vault is a new (imported)
				vault and we create new settings file for it
		"""
		self.create_settings = False

		super().__init__(
			self.welcome_screen,
			self.vault_screen,
			self.settings_screen,
			transition=MDSharedAxisTransition(
				transition_axis="x",
			),
			*args,
			**kwargs
		)

	def set_theme_from_vault_file(
		self,
		vault_name: str
	):
		try:
			theme = VaultSession.get_theme_from_vault_file(
				app_data_path=self.app_data_path,
				vault_name=vault_name
			)
		except InvalidVaultFile:
			theme = "Light"

		self.app.apply_theme(theme)

	"""
		Opens the vault and triggers screen change on success.
		Emits error on failure.
	"""
	def open_new_vault(
		self,
		dialog			: NewVaultDialog,
		vault_name		: str,
		vault_session	: VaultSession,
		pwd_manager		: PwdManager,
		settings		: Settings,
	):
		self.vault_screen.login_dialog	= dialog
		self.vault_screen.vault_session = vault_session
		self.vault_screen.pwd_manager	= pwd_manager
		self.vault_screen.settings		= settings
		self.switch_screen(
			"vault",
			vault_name=vault_name
		)

	"""
		Opens the vault and triggers screen change on success.
		Emits error on failure directly into the login dialog.
	"""
	def open_vault(
		self,
		dialog: LoginDialog,
		vault_name: str,
		password: str
	):
		password_field : PasswordInputField = dialog.password_field 
		error_widget = password_field.error_widget
		error_message = ""

		try:
			app_data_path = self.app_data_path
			vault_session = VaultSession(
				app_data_path=app_data_path,
				vault_name=vault_name,
				password=password
			)

			pwd_manager = vault_session.get_pwd_manager()
			settings = self._load_settings(vault_session)

			pwd_gen_config = settings.get_pwd_gen_config()
			pwd_manager.set_pwd_gen_config(pwd_gen_config)

			self.vault_screen.vault_session = vault_session
			self.vault_screen.settings		= settings
			self.vault_screen.pwd_manager	= pwd_manager
			self.vault_screen.login_dialog	= dialog

			self.switch_screen(
				"vault",
				vault_name=vault_name
			)
			return

		except SettingsLoadError:
			# This is handled by self._load_settings
			return
		except InvalidVaultFile:	# TODO: in this case, maybe have backup options from cloud?
			error_message = "Vault file is invalid"
		except PasswordError:
			error_message = "Incorrect Password"
		except FileNotFoundError:
			error_message = "Vault path not valid"
		except KeyLengthError:
			error_message = "Derived key has incorrect length, contact developer"
		except KeyDerivationError:
			error_message = "Failed to derive key from password"
		except VaultFormatError:
			error_message = "Vault format incorrect"
		except CorruptedVaultError:
			error_message = "Incorrect password or corrupted vault"
		except MetadataFieldModifiedError as e:
			error_message = "Vault metadata were modified"	# TODO: Fallback?
		except Exception as e:
			error_message = "Something went wrong, check log"
			log(
				message="Something went wrong while opening the vault",
				error=e
			)

		error_widget.text = error_message
		password_field.error = True

	def switch_screen(
		self,
		screen		: str,
		vault_name	: str ="",
		pwd_manager	: PwdManager | None = None,
		settings	: Settings | None = None
	):
		if (screen in ["welcome", "vault", "settings"] \
			and (
					self.current != "vault"
					or self.vault_screen_can_switch()	# current = vault? -> check if we can exit
			)
		):
			return self._switch_screen(screen, vault_name, pwd_manager, settings)

	def vault_screen_can_switch(self):
		vault_screen = self.vault_screen

		return vault_screen.force_exit_vault \
				or (vault_screen.sync_vault(on_exit=True))

	def force_exist_vault_screen(self, dialog: ErrorDialog):
		dialog.dismiss()
		self.vault_screen.force_exit_vault = True
		self.switch_screen("welcome")

	def back_to_welcome_screen(self):
		self.switch_screen("welcome")

	def back_to_vault(
		self,
		pwd_manager: PwdManager,
		vault_name	: str
	):
		self.vault_screen.pwd_manager = pwd_manager
		self.vault_screen.login_dialog = MDDialog()	# bogus dialog
		self.switch_screen(
			"vault",
			vault_name=vault_name
		)
		return

	def lock_vault(self):
		# Sync any changes before locking the vault
		sync_success = self.vault_screen.sync_vault(
			on_exit=False,
			error_dialog=False
		)

		self._switch_screen("welcome")

		if not sync_success:
			self.show_error_dialog(
				error_title="Synchronization Failed",
				error_message="Failed to synchronize vault during emergency lockdown"
			)


	def exit_app(self):
		self.app.stop()

	"""
		kwargs:
			error_title: str,
			error_message: str,
			first_button_label: str = "dismiss",
			second_button_label: str = "",
			first_button_callback: Callable | None = None,
			second_button_callback: Callable | None = None,
	"""
	def show_error_dialog(
		self,
		**kwargs
	):
		self.error_dialog = ErrorDialog(**kwargs)
		self.error_dialog.open()

	def switch_top_bar(
		self,
		widget: Widget,
		padding: str = "0dp"
	):
		widget.size_hint = (1,1)

		# Detach search bar, if attached
		for child in self.top_container.children:
			if isinstance(child, SearchBar):
				child.detach()

		self.top_container.clear_widgets()
		self.top_container.add_widget(widget)
		self.top_container.padding = padding

	def _switch_screen(
		self,
		screen		: str,
		vault_name	: str = "",
		pwd_manager	: PwdManager | None = None,
		settings	: Settings | None = None,
		lock_vault	: bool = False,
	):
		attribute = f"{screen}_screen"

		try:
			screen_object = getattr(self, attribute)	# example: vault_screen
		except AttributeError:
			ErrorDialog(
				error_title="Error",
				error_message="Could not switch screens, check log.",
				first_button_callback=lambda *_: self.exit_app()		# if lock_vault flag is set
							if lock_vault else None						# 'Dismiss' closes the app
			).open()
			log(
				message=f"Attribute {attribute} is not associated with the screen manager option: Screen: {screen}."
			)

			return

		if screen in ["vault", "settings"]:
			screen_object.vault_name = vault_name

		if screen == "settings":
			screen_object.pwd_manager					= pwd_manager
			screen_object.settings_obj					= settings
			screen_object.sync_callback					= self.vault_screen.sync_vault
			screen_object.increment_version_callback	= self.vault_screen.increment_change_version

		if self.current == "vault":
			self.app.close_all_dialogs()

		screen_object.top_bar = self.top_container
		self.current = screen

	"""
		@raises:
			- SettingsLoadError
	"""
	def _load_settings(
		self,
		vault_session: VaultSession
	) -> Settings:
		if self.create_settings:
			# This vault is imported, create a fresh settings file for it
			settings = vault_session.create_settings()

			self.create_settings = False
			return settings

		error_message = ""
		try:
			return vault_session.get_settings()

		except NoVaultFileError:
			error_message = "Settings file was not found."
		except InvalidVaultFile:
			error_message = "Settings file is invalid."
		except SettingsFieldModifiedError:
			error_message = "Settings file was illegally modified."
		except OSError:
			self.show_error_dialog(
				error_title="Fatal error:",
				error_message="Failed to load settings, check log."
			)
			raise SettingsLoadError

		log("Debug")

		self.show_error_dialog(
			error_title="Error",
			error_message=f"{error_message} Loading default settings."
		)

		try:
			return vault_session.create_settings()
		except:
			self.show_error_dialog(
				error_title="Error",
				error_message="Failed to laod default settings."
			)
			raise SettingsLoadError
