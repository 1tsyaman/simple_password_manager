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

class ChangePasswordDialog(CustomDialog):
	def __init__(
		self,
		change_password_callback: Callable,
		*args,
		**kwargs
	):
		self.password_field				= PasswordInputField(
			title="New Password"
		)
		self.confirm_password_field		= PasswordInputField(
			title="Confirm New Password"
		)
		self.change_password_callback 	= change_password_callback

		super().__init__(
			MDDialogIcon(
				icon="safe",
			),

			MDDialogHeadlineText(
				text="Change vault password",
			),

			MDDialogContentContainer(
				self.password_field,
				self.confirm_password_field,
				orientation="vertical",
				spacing="30dp"
			),

			MDDialogButtonContainer(
				Widget(),

				MDButton(
					MDButtonText(text="Cancel"),
					style="text",
					on_release=lambda *_: self._dismiss()
				),

				MDButton(
					MDButtonText(text="Confirm"),
					style="text",
					on_release=lambda *_: self._confirm()
				),

				spacing="8dp",
			),
			*args,
			**kwargs,
		)

	def _dismiss(self):
		self.dismiss()

	def _confirm(self):
		password		= self.password_field.text
		conf_password	= self.confirm_password_field.text

		self.change_password_callback(
			dialog=self,
			password=password,
			conf_password=conf_password
		)

	def on_enter_key(self) -> bool:
		self._confirm()
		return True

	def on_escape_key(self) -> bool:
		self._dismiss()
		return True