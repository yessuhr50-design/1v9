class_name PlayerInput
extends Node3D
## Local human control for a Contestant: keyboard + mouse-look third-person camera.

signal interact_pressed
signal add_bot_pressed

var contestant: Contestant
var yaw := 0.0
var pitch := -0.32
var camera: Camera3D
var _arm: SpringArm3D
var _pivot: Node3D

func _ready() -> void:
	contestant = get_parent()
	_pivot = Node3D.new()
	_pivot.name = "CamPivot"
	_pivot.top_level = true
	add_child(_pivot)
	_arm = SpringArm3D.new()
	_arm.spring_length = 5.0
	_arm.margin = 0.2
	_arm.collision_mask = 1   # world only, props and players don't shove the camera around
	var probe := SphereShape3D.new()
	probe.radius = 0.25
	_arm.shape = probe
	_pivot.add_child(_arm)
	camera = Camera3D.new()
	camera.fov = 65.0
	camera.current = true
	_arm.add_child(camera)
	yaw = contestant.facing.get_euler().y + PI

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		yaw -= event.relative.x * 0.004
		pitch = clamp(pitch - event.relative.y * 0.004, -1.2, 0.5)
	elif event is InputEventMouseButton and event.pressed:
		if Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		elif event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_arm.spring_length = max(_arm.spring_length - 0.4, 2.0)
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_arm.spring_length = min(_arm.spring_length + 0.4, 9.0)
		elif event.button_index == MOUSE_BUTTON_LEFT:
			interact_pressed.emit()
	elif event.is_action_pressed("release_mouse"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif event.is_action_pressed("interact"):
		interact_pressed.emit()
	elif event.is_action_pressed("flop"):
		contestant.flop()
	elif event.is_action_pressed("face_next"):
		contestant.next_face()
	elif event.is_action_pressed("add_bot"):
		add_bot_pressed.emit()

func _physics_process(_delta: float) -> void:
	contestant.move_input = Input.get_vector("move_left", "move_right", "move_back", "move_forward")
	contestant.move_basis = Basis(Vector3.UP, yaw)
	contestant.wants_run = Input.is_action_pressed("run")
	if Input.is_action_just_pressed("jump"):
		contestant.wants_jump = true
	contestant.talking = Input.is_action_pressed("talk")

func _process(delta: float) -> void:
	var target := contestant.global_position + Vector3(0, 1.6, 0)
	_pivot.global_position = _pivot.global_position.lerp(target, clamp(delta * 12.0, 0.0, 1.0))
	_pivot.global_basis = Basis.from_euler(Vector3(pitch, yaw, 0))
