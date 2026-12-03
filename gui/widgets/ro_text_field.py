from collections.abc import Callable

from gui.widgets.input_field import InputFieldWithButton
from gui.constants import PASSWORD_MASK


class ReadOnlyTextField(InputFieldWithButton):
	def __init__(
		self,
		leading_icon	: str,
		text			: str,
		copy_callback	: Callable[[str], object] | None = None,
		multiline		: bool = False,
		write_tab		: bool = False,
		*args,
		**kwargs
	):
		super().__init__(
			leading_icon,
			text,
			"content-copy",
			None,
			multiline,
			write_tab,
			*args,
			**kwargs
		)

		self.copy_callback = copy_callback
		self.field.readonly = True
		self.field.is_focusable = False

		if self.copy_callback is not None:
			self._enable_button()

	def button_callback(self) -> None:
		if self.copy_callback is not None:
			self.copy_callback(self.field.text)

	def set_read_only(self):
		self.field.focus = False
		self.field.readonly = True
		self.field.is_focusable = False

	def set_read_write(self):
		self.field.readonly		= False
		self.field.is_focusable	= True


class PasswordReadOnlyText(ReadOnlyTextField):
	def __init__(
		self,
		*args,
		**kwargs
	):
		super().__init__(
			*args,
			**kwargs
		)

		self.field.password				= True
		self.field.password_mask		= PASSWORD_MASK
		self.field.trailing_icon		= "eye"
		self.field.trailing_callback	= self.toggle_password_mask

	def set_read_only(self):
		self.field.set_password_masked(True)

		return super().set_read_only()

	def set_read_write(self):
		self.field.set_password_masked(False)

		return super().set_read_write()

	def toggle_password_mask(self):
		self.field.toggle_password_mask()


class TotpReadOnlyTextField(ReadOnlyTextField):
	def __init__(
		self,
		secondary_icon		: str = "",
		secondary_callback	: Callable[[], object] | None = None,
		*args,
		**kwargs
	):
		# True -> primary callback: copy
		# False -> secondary callback
		self.primary_callback	= True
		self.secondary_callback = secondary_callback
		self.secondary_icon		= secondary_icon

		super().__init__(
			*args,
			**kwargs
		)

	def button_callback(self) -> None:
		if self.primary_callback:
			if self.copy_callback is not None:
				totp_code = self.field.text[:3] + self.field.text[4:7]
				self.copy_callback(totp_code)
		else:
			if self.secondary_callback is not None:
				self.secondary_callback()

	def toggle_secondary_callback(self):
		"""
			Switches between the copy and secondary callback and icon.
		"""
		self.primary_callback = not self.primary_callback

		if self.primary_callback:
			self.button.icon	= "content-copy"
			enable_condition	= self.copy_callback is not None
		else:
			self.button.icon	= self.secondary_icon
			enable_condition	= self.secondary_callback is not None

		if enable_condition:
			self._enable_button()
		else:
			self._disable_button()