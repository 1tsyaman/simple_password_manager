from kivy.core.window import Window, WindowBase
from kivy.uix.textinput import TextInput
from kivymd.uix.dialog import MDDialog#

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

	def on_open(self, *args) -> None:
		super().on_open(*args)
		Window.bind(on_key_down=self._on_keyboard)

	def on_dismiss(self, *args) -> None:
		super().on_dismiss(*args)
		Window.unbind(on_key_down=self._on_keyboard)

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

		if key == ENTER_KEY:
			if self._multiline_has_focus():
				"""
					If a multiline text field has focus, then enter inserts a new line
						-> Don't consume the event
				"""
				return False

			return self.on_enter_key()

		if key == ESCAPE_KEY:
			if self.__field_has_focus():
				"""
					If a text field has focus, then escape exists focus mode
						-> Don't consume the event
				"""
				return False

			return self.on_escape_key()

		if key == TAB_KEY:
			return self.on_tab_key()

		return False

	def on_enter_key(self) -> bool:
		"""
			Method should return True to consume event
		"""
	
		return False

	def on_escape_key(self) -> bool:
		"""
			Method should return True to consume event
		"""
		return False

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
			for widget in self.walk()
		)

	def __field_has_focus(self) -> bool:
		"""
			Checks if there is currently a text field
				in focus now.
		"""
		return any(
			isinstance(widget, TextInput)
			and widget.focus
			for widget in self.walk()
		)