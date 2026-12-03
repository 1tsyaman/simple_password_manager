from __future__ import annotations
from collections.abc import Callable

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField

from gui.widgets.input_field import InputFieldWithButton


class TextSetting(MDBoxLayout):
	def __init__(
		self,
		title					: str,
		value					: str,
		set_value_callback		: Callable[[str], object],
		text_cleanup_callback	: Callable[[str], str] | None = None,
		button_icon				: str = "",
		button_callback			: Callable[[TextSetting], object] | None = None,
		*args,
		**kwargs
	):
		"""
			Creates an editable text setting with an optional action button.

			Args:
				title:					Label displayed above the text field.
				value:					Initial value of the text field.
				set_value_callback:		Callback invoked with the updated value
										whenever the text changes.
				text_cleanup_callback:	Optional callback that takes the input text
										and returns a cleaned or normalized string
										before the value is saved.
				button_icon:			Icon displayed on the action button; empty omits it.
				button_callback:		Callback invoked with this TextSetting when
										the button is pressed. If None, a configured
										button is disabled but remains visible.
				*args:					Additional positional arguments for MDBoxLayout.
				**kwargs:				Additional keyword arguments for MDBoxLayout.
		"""
		super().__init__(
			orientation="vertical",
			adaptive_height=True,
			spacing=dp(4),
			*args,
			**kwargs
		)

		self.set_value_callback		= set_value_callback
		self.text_cleanup_callback	= text_cleanup_callback
		
		self.add_widget(
			MDLabel(
				text=title,
				adaptive_height=True
			)
		)

		if len(button_icon) == 0:
			"""
				If no button icon is provided -> MDTextField
			"""
			self.input = MDTextField(
				text=value,
				multiline=False,
				write_tab=False,
			)
			self.field = self.input			# The widget itself is the text field

		else:
			"""
				Else -> InputFieldWithButton
			"""
			self.input = InputFieldWithButton(
				text=value,
				button_icon=button_icon,
				button_callback=(
					None if button_callback is None
					else lambda *_: button_callback(self)
				),
			)

			self.field = self.input.field	# The field is a part of the widget

		self.field.mode = "outlined"

		"""
			Bind _set_value as a hook for changes in the property
				text of the text field.
				-> Whenever field.text is updated, _set_value is called
					with the new value
		"""
		self.field.bind(
			text=lambda _, text: self._set_value(text)
		)

		self.add_widget(self.input)

	def set_value(
		self,
		value: str
	) -> None:
		self.field.text = value

	def _set_value(
		self,
		value: str
	):
		if self.text_cleanup_callback is not None:
			value = self.text_cleanup_callback(value)

			# only update if we changed the user's input
			if value != self.field.text:
				self.field.text = value
				return

		# only set the value once after clean up
		self.set_value_callback(value)