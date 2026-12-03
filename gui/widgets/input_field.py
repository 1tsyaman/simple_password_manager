from __future__ import annotations
from collections.abc import Callable

from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton

from kivymd.uix.textfield import (
	MDTextFieldHelperText,
	MDTextFieldHintText,
	MDTextFieldLeadingIcon,
)

from gui.widgets.focusable_text_field import FocusableTextField
from gui.constants import PASSWORD_MASK

"""
	To communicate incorrect input:
		input = InputField(...)
		...
		input.error_widget.text = "Some error meesage"
		input.error = True
"""
class InputField(FocusableTextField):
	def __init__(
		self,
		*args,
		title: str,
		icon: str = "",
		password: bool = False,	# defines if text is masked or not
		trailing_icon: str = "",
		trailing_callback: Callable | None = None,
		**kwargs
	):
		self.error_widget = MDTextFieldHelperText(
			text="Initial message",
			mode="on_error"
		)

		super().__init__(
			MDTextFieldLeadingIcon(
				icon=icon,
				theme_icon_color="Custom",
				icon_color_normal="mediumaquamarine",
				icon_color_focus="tan",
			),

			self.error_widget,

			MDTextFieldHintText(
				text=title,
				text_color_normal="mediumaquamarine",
				text_color_focus="tan",
			),

			trailing_icon=trailing_icon,
			trailing_callback=trailing_callback,

			mode="outlined",
			fill_color_normal="lightcyan",
			fill_color_focus="lightsteelblue",
			theme_line_color="Custom",
			line_color_normal="mediumaquamarine",
			line_color_focus="tan",
			password=password,
			password_mask=PASSWORD_MASK,

			*args,
			**kwargs
		)

class PasswordInputField(InputField):
	def __init__(
		self,
		*args,
		title				: str,
		password_mask		: bool = True,
		icon				: str = "lock",
		trailing_icon		: str = "eye",
		trailing_callback	: Callable | None = None,
		**kwargs
	):
		super().__init__(
			*args,
			title=title,
			icon=icon,
			password=password_mask,
			trailing_icon=trailing_icon,
			trailing_callback=(
				self.toggle_password_mask
				if trailing_callback is None and trailing_icon == "eye"
				else trailing_callback
			),
			**kwargs
		)

class InputFieldWithButton(MDBoxLayout):
	def __init__(
		self,
		leading_icon	: str = "",
		text			: str = "",
		button_icon		: str = "",
		button_callback	: Callable[[InputFieldWithButton, str], object] | None = None,	# if no callback is passed, the button is disabled (but visible),
		multiline		: bool = False,
		write_tab		: bool = False,
		*args,
		**kwargs
	):
		super().__init__(
			orientation="horizontal",
			adaptive_height=True,
			spacing="4dp",
			*args,
			**kwargs
		)
		self._button_callback = button_callback

		field_widgets = []

		if len(leading_icon) != 0:
			field_widgets.append(
				MDTextFieldLeadingIcon(
					icon=leading_icon,
				)
			)

		self.field = FocusableTextField(
			*field_widgets,
			text=text,
			multiline=multiline,
			write_tab=write_tab,
			size_hint_x=1,
		)

		self.button = MDIconButton(
			icon=button_icon,
			pos_hint={
				"center_x": 0.5,
				"center_y": 0.5,
			},
			on_release=lambda _: self.button_callback()
		)

		if button_callback is None:
			self._disable_button()

		self.add_widget(self.field)
		self.add_widget(self.button)

	def set_text(self, text: str):
		self.field.text = text

	def get_text(self) -> str:
		return self.field.text

	def button_callback(self):
		if self._button_callback is not None:
			self._button_callback(
				self,
				self.field.text
			)

	def _disable_button(self) -> None:
		self.button.opacity = 0.5
		self.button.disabled = True

	def _enable_button(self) -> None:
		self.button.opacity = 1
		self.button.disabled = False