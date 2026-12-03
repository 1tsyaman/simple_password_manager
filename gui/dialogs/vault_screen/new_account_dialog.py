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

class NewAccountDialog(CustomDialog):
	def __init__(
		self,
		add_account_callback	: Callable,
		random_pwd_callback		: Callable[[], str],
		*args,
		**kwargs
	):
		self.website_field				= InputField(
			title="Website",
			icon="web"
		)
		self.username_field				= InputField(
			title="Username",
			icon="account"
		)
		self.password_field				= PasswordInputField(
			title="Password",
			icon="key",
			password_mask=False,
			trailing_icon="dice-multiple-outline",
			trailing_callback=lambda *_: setattr(self.password_field, "text", random_pwd_callback())
		)
		self.description_field			= InputField(
			title="Description",
			icon="text",
			multiline=True
		)
		self.add_account_callback		= add_account_callback

		super().__init__(
			MDDialogIcon(
				icon="account",
			),

			MDDialogHeadlineText(
				text="Add new account",
			),

			MDDialogContentContainer(
				self.website_field,
				self.username_field,
				self.password_field,
				self.description_field,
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
					MDButtonText(text="Add"),
					style="text",
					on_release=lambda *_: self._add()
				),

				spacing="8dp",
			),
			*args,
			**kwargs,
		)

	def _dismiss(self):
		self.dismiss()

	def _add(self):
		website			= self.website_field.text
		username		= self.username_field.text
		password		= self.password_field.text
		description		= self.description_field.text

		self.add_account_callback(
			dialog=self,
			website=website,
			username=username,
			password=password,
			description=description
		)

	def on_enter_key(self) -> bool:
		self._add()
		return True

	def on_escape_key(self) -> bool:
		self._dismiss()
		return True