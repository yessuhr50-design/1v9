extends Node
## Registers input actions at startup so project.godot stays readable.

const KEYS := {
	"move_forward": [KEY_W, KEY_UP], "move_back": [KEY_S, KEY_DOWN],
	"move_left": [KEY_A, KEY_LEFT], "move_right": [KEY_D, KEY_RIGHT],
	"jump": [KEY_SPACE], "run": [KEY_SHIFT], "interact": [KEY_E], "flop": [KEY_R],
	"face_next": [KEY_F], "talk": [KEY_T], "add_bot": [KEY_B], "release_mouse": [KEY_ESCAPE],
}

func _enter_tree() -> void:
	for action in KEYS:
		if not InputMap.has_action(action):
			InputMap.add_action(action)
		for k in KEYS[action]:
			var ev := InputEventKey.new()
			ev.physical_keycode = k
			InputMap.action_add_event(action, ev)
