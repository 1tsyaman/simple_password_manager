from kivy.core.window import Window, WindowBase
from kivy.uix.textinput import TextInput
from kivymd.uix.dialog import MDDialog

from gui.constants import (
	ENTER_KEY,
	ESCAPE_KEY,
	TAB_KEY,
)

class CustomDialog(MDDialog):
	"""
		Custom dialog that provides the following hooks on keystrokes:
			-> on keystroke X calls 
				1. ENTER		: Calls method on_enter_key
				2. ESCAPE		: Calls method on_escape_key
				3. TAB			: Calls method on_tab_key
		
			-> Subclasses should override the hook methods
	"""

	_dialog_active = False

	def on_open(self, *args) -> None:
		self._dialog_active = True
		Window.bind(on_key_down=self._on_keyboard)

	def dismiss(self, *args) -> None:
		if self._dialog_active:
			super().dismiss(*args)

	def on_dismiss(self, *args) -> None:
		self._dialog_active = False
		Window.unbind(on_key_down=self._on_keyboard)
		for widget in self.walk(restrict=True):
			if isinstance(widget, TextInput) and widget.focus:
				widget.focus = False

	def _on_keyboard(
		self,
		window		: WindowBase,
		key			: int,
		scancode	: int		| None = None,
		codepoint	: str		| None = None,
		modifiers	: list[str]	| None = None,
	) -> bool:
		"""
			Args:
				window		: Window dispatching the event
				key			: Numerical key code
				scancode	: Physical key identifier
				codepoint	: Character associated with the key
				modifiers	: Active modifier keys ["ctrl", "shift"]
		"""

		# A stacked confirmation or error dialog must own its keyboard input.
		top_dialog = next((widget for widget in Window.children if isinstance(widget, MDDialog)), None)
		if top_dialog is not self or not self._dialog_active:
			return False

		if key == ENTER_KEY:
			if self._multiline_has_focus():
				"""
					If a multiline text field has focus, then enter inserts a new line
						-> Don't consume the event
				"""
				return False

			return self.on_enter_key()

		if key == ESCAPE_KEY:
			# First Escape leaves the focused field; the next invokes the hook.
			for widget in self.walk(restrict=True):
				if isinstance(widget, TextInput) and widget.focus:
					widget.focus = False
					return True

			return self.on_escape_key()

		if key == TAB_KEY:
			if self.on_tab_key():
				return True
			return self._cycle_text_fields(modifiers or [])

		return False

	def on_enter_key(self) -> bool:
		"""
			Method should return True to consume event
		"""
	
		return False

	def on_escape_key(self) -> bool:
		"""Dismiss by default; never pass Escape to the underlying screen."""
		if self.auto_dismiss:
			self.dismiss()
		return True

	def on_tab_key(self) -> bool:
		"""
			Method should return True to consume event
		"""
		return False


	def _multiline_has_focus(self) -> bool:
		"""
			Checks if there is currently a multiline text field
				in focus now.
		"""
		return any(
			isinstance(widget, TextInput)
			and widget.focus
			and widget.multiline
			and not widget.readonly
			for widget in self.walk(restrict=True)
		)

	def _cycle_text_fields(self, modifiers: list[str]) -> bool:
		if {"ctrl", "alt", "meta", "super", "compose"}.intersection(modifiers):
			return False

		fields = [
			widget for widget in self.walk(restrict=True)
			if isinstance(widget, TextInput)
			and widget.is_focusable and not widget.disabled and not widget.readonly
		]
		if not fields:
			return True

		step = -1 if "shift" in modifiers else 1
		for index, field in enumerate(fields):
			if field.focus:
				if field.write_tab and step == 1:
					return False
				field.focus = False
				fields[(index + step) % len(fields)].focus = True
				return True

		fields[0 if step == 1 else -1].focus = True
		return True