from collections.abc import Callable

from kivy.uix.widget import Widget

from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.dialog import (
	MDDialogIcon,
	MDDialogHeadlineText,
	MDDialogContentContainer,
	MDDialogButtonContainer
)

from gui.dialogs.custom_dialog import CustomDialog
from gui.widgets.input_field import InputField, PasswordInputField

class LoginDialog(CustomDialog):
	def __init__(
		self,
		vault: str,
		login_callback: Callable,
		*args,
		**kwargs
	):
		self.password_field = PasswordInputField(
			title="Password"
		)
		self.vault = vault
		self.login_callback = login_callback

#		self.loading_indicator = MDCircularProgressIndicator(	We don't need loading indicator for now
#			size_hint=(None, None),
#			pos_hint={"center_x": 0.5},
#			size=("32dp", "32dp"), 
#			active=False,	# active -> visible
#		)

		super().__init__(
			MDDialogIcon(
				icon="safe",
			),

			MDDialogHeadlineText(
				text=f"Unlock {vault}",
			),

			MDDialogContentContainer(
				self.password_field,
#				self.loading_indicator,
				orientation="vertical",
				spacing="10dp",
			),

			MDDialogButtonContainer(
				Widget(),

				MDButton(
					MDButtonText(text="Cancel"),
					style="text",
					on_release=lambda *_: self._dismiss()
				),

				MDButton(
					MDButtonText(text="Accept"),
					style="text",
					on_release=lambda *_: self._accept()
				),

				spacing="8dp",
			),
			*args,
			**kwargs,
		)

	def _dismiss(self):
		self.dismiss()

	def _accept(self):
		password = self.password_field.text
		self.login_callback(
			dialog=self,
			vault_name=self.vault,
			password=password
		)

	def toggle_password_mask(self):
		self.password_field.toggle_password_mask()

	def on_enter_key(self) -> bool:
		self._accept()
		return True

	def on_escape_key(self) -> bool:
		self._dismiss()
		return True
