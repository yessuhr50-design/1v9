class_name Contestant
extends CharacterBody3D
## One player (human or bot). Movement, procedural goofy animation, faces, suit colour, cosmetics.
## The model faces +Z; its left is +X. Bones use Mixamo names ("mixamorig_Hips" after import).

signal flopped

const MODEL := preload("res://assets/characters/contestant.glb")
const FACES := ["neutral", "happy", "grin", "talk", "shocked", "scared", "angry", "sad",
		"crying", "dead", "dizzy", "love", "smug", "sleepy", "derp", "determined"]
const COSMETICS := ["", "propeller_beanie", "traffic_cone", "cardboard_box", "toast", "big_bow", "mushroom_cap",
		"trash_lid", "hot_dog", "bedsheet_ghost", "frog_hood", "gentleman", "jelly_dome", "milk_carton",
		"potted_cactus", "eggshell"]
const SOCKET := Vector3(0, 1.52, 0)   # head-top socket in model space (where cosmetics attach)

const WALK_SPEED := 4.2
const RUN_SPEED := 7.0
const ACCEL := 14.0
const AIR_ACCEL := 4.0
const GRAVITY := 22.0
const JUMP_VELOCITY := 7.5

@export var display_name := "Player"
@export var is_bot := false

var move_input := Vector2.ZERO      # x = right, y = forward (camera/world relative, set by the owner)
var move_basis := Basis.IDENTITY    # yaw basis the input is relative to
var wants_run := false
var wants_jump := false
var talking := false
var in_ball_pit := false

var suit_color := Color("#FF8A3D")
var suit_name := "Tangerine"
var face := "neutral"
var cosmetic := ""
var is_ready := false
var vote := ""

var model: Node3D
var skeleton: Skeleton3D
var _mesh: MeshInstance3D
var _suit_mat: StandardMaterial3D
var _face_mat: StandardMaterial3D
var _hat_attach: BoneAttachment3D
var _hat: Node3D
var _bones := {}
var _phase := 0.0
var _anim_speed := 0.0
var _flop_time := 0.0
var _reach_time := 0.0
var _squash := 0.0
var _was_on_floor := true
var _talk_clock := 0.0
var _face_textures := {}
var facing := Basis.IDENTITY   # yaw only; the model is drawn from this

func _ready() -> void:
	var shape := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.32
	cap.height = 1.5
	shape.shape = cap
	shape.position.y = 0.76
	add_child(shape)
	floor_snap_length = 0.3
	collision_layer = 4          # Hub.LAYER_PLAYERS
	collision_mask = 1 | 2 | 4   # world, props, other players

	model = Node3D.new()
	model.name = "Model"
	add_child(model)
	var inst: Node3D = MODEL.instantiate()
	model.add_child(inst)
	skeleton = inst.find_children("*", "Skeleton3D", true, false)[0]
	_mesh = inst.find_children("*", "MeshInstance3D", true, false)[0]
	for i in _mesh.mesh.get_surface_count():
		var m: StandardMaterial3D = _mesh.mesh.surface_get_material(i).duplicate()
		_mesh.set_surface_override_material(i, m)
		if m.resource_name.begins_with("Suit"):
			_suit_mat = m
		elif m.resource_name.begins_with("Face"):
			_face_mat = m
			_face_mat.texture_repeat = false
	for b in ["Hips", "Spine", "Spine1", "Head", "LeftArm", "RightArm", "LeftForeArm", "RightForeArm",
			"LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg"]:
		_bones[b] = skeleton.find_bone("mixamorig_" + b)
	_hat_attach = BoneAttachment3D.new()
	_hat_attach.bone_name = "mixamorig_Head"
	skeleton.add_child(_hat_attach)
	set_suit(suit_color, suit_name)
	set_face(face)
	set_cosmetic(cosmetic)

# ------------------------------------------------------------------ looks
func set_suit(c: Color, cname := "") -> void:
	suit_color = c
	suit_name = cname
	if _suit_mat:
		_suit_mat.albedo_color = c

func set_face(f: String) -> void:
	face = f
	_show_face(f)

func _show_face(f: String) -> void:
	if not _face_mat:
		return
	if not _face_textures.has(f):
		_face_textures[f] = load("res://assets/faces/%s.png" % f)
	_face_mat.albedo_texture = _face_textures[f]

func next_face() -> void:
	var i := FACES.find(face)
	var f: String = FACES[(i + 1) % FACES.size()]
	if f == "talk" or f == "dead":   # those two are driven by voice / flopping
		f = FACES[(i + 2) % FACES.size()]
	set_face(f)

func set_cosmetic(c: String) -> void:
	cosmetic = c
	if _hat:
		_hat.queue_free()
		_hat = null
	if c == "" or not _hat_attach:
		return
	_hat = load("res://assets/cosmetics/%s.glb" % c).instantiate()
	_hat_attach.add_child(_hat)
	# hat sits at the socket while the skeleton is at rest; the attachment carries it from then on
	var head_rest := skeleton.get_bone_global_rest(skeleton.find_bone("mixamorig_Head"))
	_hat.transform = head_rest.affine_inverse() * Transform3D(Basis.IDENTITY, SOCKET)

func next_cosmetic() -> void:
	set_cosmetic(COSMETICS[(COSMETICS.find(cosmetic) + 1) % COSMETICS.size()])

# ------------------------------------------------------------------ actions
func flop() -> void:
	if _flop_time > 0.0:
		return
	_flop_time = 2.6
	velocity += facing.z * 3.0 + Vector3.UP * 3.0
	flopped.emit()

func is_flopped() -> bool:
	return _flop_time > 0.0

func reach() -> void:
	_reach_time = 0.35

func bounce(strength: float) -> void:
	velocity.y = strength
	_squash = 0.35

# ------------------------------------------------------------------ physics
func _physics_process(delta: float) -> void:
	var on_floor := is_on_floor()
	if not on_floor:
		velocity.y -= GRAVITY * delta
	elif not _was_on_floor:
		_squash = clamp(-velocity.y * 0.02, 0.1, 0.35) if velocity.y < 0 else 0.15
	_was_on_floor = on_floor

	var control := _flop_time <= 0.0
	var dir := Vector3.ZERO
	if control and move_input.length() > 0.01:
		var fwd := -move_basis.z
		var right := move_basis.x
		fwd.y = 0
		right.y = 0
		dir = (right.normalized() * move_input.x + fwd.normalized() * move_input.y)
		if dir.length() > 1.0:
			dir = dir.normalized()
	var speed := RUN_SPEED if wants_run else WALK_SPEED
	if in_ball_pit:
		speed *= 0.45
	var target := dir * speed
	var a := (ACCEL if on_floor else AIR_ACCEL) * (0.3 if not control else 1.0)
	velocity.x = move_toward(velocity.x, target.x, a * speed * delta)
	velocity.z = move_toward(velocity.z, target.z, a * speed * delta)
	if control and wants_jump and on_floor:
		velocity.y = JUMP_VELOCITY * (0.8 if in_ball_pit else 1.0)
	wants_jump = false
	if on_floor and dir.length() > 0.1:
		_try_step_up(dir.normalized() * max(Vector2(velocity.x, velocity.z).length(), 1.0) * delta * 2.0)
	var pre_velocity := velocity
	move_and_slide()
	_push_props(pre_velocity, delta)

	if dir.length() > 0.05 and control:
		var want := Basis.looking_at(dir, Vector3.UP, true)
		facing = facing.slerp(want, clamp(delta * 12.0, 0.0, 1.0)).orthonormalized()

const STEP_HEIGHT := 0.4

func _try_step_up(motion: Vector3) -> void:
	## Climb low ledges (podium rim, pads) instead of bonking into them.
	if not test_move(global_transform, motion):
		return
	var up := Transform3D(global_basis, global_position + Vector3.UP * STEP_HEIGHT)
	if test_move(global_transform, Vector3.UP * STEP_HEIGHT) or test_move(up, motion):
		return
	global_position.y += STEP_HEIGHT
	global_position += motion
	apply_floor_snap()

func _push_props(pre_velocity: Vector3, delta: float) -> void:
	## Characters don't push rigid bodies on their own: shove what we walk into, weigh down what we stand on.
	for i in get_slide_collision_count():
		var col := get_slide_collision(i)
		var body := col.get_collider() as RigidBody3D
		if body == null:
			continue
		var n := col.get_normal()
		var point := col.get_position() - body.global_position
		if n.y > 0.6:   # standing on it (seesaw!)
			body.apply_impulse(Vector3.DOWN * 70.0 * delta, point)
		else:
			var push := -n
			push.y = 0
			var strength: float = max(pre_velocity.dot(push.normalized()), 0.0)
			body.apply_impulse(push.normalized() * strength * 6.0 * delta * (2.0 if wants_run else 1.0), point)

# ------------------------------------------------------------------ procedural animation
func _process(delta: float) -> void:
	var hv := Vector2(velocity.x, velocity.z).length()
	_anim_speed = lerp(_anim_speed, clamp(hv / RUN_SPEED, 0.0, 1.0), clamp(delta * 8.0, 0.0, 1.0))
	_phase += delta * (4.0 + 9.0 * _anim_speed)
	_squash = move_toward(_squash, 0.0, delta * 1.5)
	_reach_time = max(_reach_time - delta, 0.0)

	if _flop_time > 0.0:
		_flop_time -= delta
		_show_face("dead")
	elif talking:
		_talk_clock += delta
		_show_face("talk" if fmod(_talk_clock * 7.0, 2.0) < 1.0 else face)
	else:
		_show_face(face)

	var s := sin(_phase)
	var c := cos(_phase)
	var air := not is_on_floor()
	var flop_amt: float = clamp(_flop_time / 0.4, 0.0, 1.0) if _flop_time > 0.0 else 0.0
	if _flop_time > 2.2:
		flop_amt = clamp((2.6 - _flop_time) / 0.4, 0.0, 1.0)

	# whole-body bob, squash and flop (fall over backwards)
	var bob: float = abs(s) * 0.06 * _anim_speed
	var sq: float = _squash * (1.0 - flop_amt)
	model.position = Vector3(0, bob - (0.5 if in_ball_pit else 0.0) + flop_amt * 0.3, 0)
	var yaw_basis := facing
	model.basis = yaw_basis.scaled(Vector3(1.0 + sq * 0.5, 1.0 - sq, 1.0 + sq * 0.5))
	if flop_amt > 0.0:
		model.basis = yaw_basis * Basis(Vector3.RIGHT, -PI / 2 * flop_amt)

	# arms: hang down from the T-pose, swing while walking, flail in the air
	var arm_down := deg_to_rad(72.0)
	var swing := deg_to_rad(38.0) * _anim_speed * s
	var flail := 0.0
	if air:
		arm_down = deg_to_rad(-35.0 + 25.0 * sin(_phase * 2.3))
		flail = deg_to_rad(30.0) * c
	if flop_amt > 0.0:
		arm_down = lerp(arm_down, deg_to_rad(10.0), flop_amt)
	_pose("LeftArm", Quaternion(Vector3.RIGHT, -swing + flail) * Quaternion(Vector3.FORWARD, arm_down))
	_pose("RightArm", Quaternion(Vector3.RIGHT, swing - flail) * Quaternion(Vector3.FORWARD, -arm_down))
	_pose("LeftForeArm", Quaternion(Vector3.UP, -0.35 - 0.3 * _anim_speed))
	_pose("RightForeArm", Quaternion(Vector3.UP, 0.35 + 0.3 * _anim_speed))
	if _reach_time > 0.0:  # slap / grab with the right arm
		_pose("RightArm", Quaternion(Vector3.UP, deg_to_rad(80.0)))
		_pose("RightForeArm", Quaternion.IDENTITY)

	# legs: simple stepping cycle, tucked in the air
	var step := deg_to_rad(32.0) * _anim_speed * s
	var tuck := deg_to_rad(35.0) if air else 0.0
	_pose("LeftUpLeg", Quaternion(Vector3.RIGHT, -step - tuck))
	_pose("RightUpLeg", Quaternion(Vector3.RIGHT, step - tuck * 0.5))
	_pose("LeftLeg", Quaternion(Vector3.RIGHT, deg_to_rad(40.0) * _anim_speed * max(0.0, c) + tuck * 1.2))
	_pose("RightLeg", Quaternion(Vector3.RIGHT, deg_to_rad(40.0) * _anim_speed * max(0.0, -c) + tuck * 0.6))

	# waddle + lean + head bobble
	_pose("Hips", Quaternion(Vector3.FORWARD, deg_to_rad(7.0) * _anim_speed * s))
	_pose("Spine1", Quaternion(Vector3.RIGHT, deg_to_rad(10.0) * _anim_speed))
	_pose("Head", Quaternion(Vector3.FORWARD, deg_to_rad(5.0) * sin(_phase * 0.5 + 1.0) + deg_to_rad(4.0) * _anim_speed * c))

func _pose(bone: String, q_model: Quaternion) -> void:
	## Rotate a bone by q (expressed in model space) on top of its rest pose.
	var i: int = _bones[bone]
	var g := skeleton.get_bone_global_rest(i).basis
	var local := skeleton.get_bone_rest(i).basis * (g.inverse() * Basis(q_model) * g)
	skeleton.set_bone_pose_rotation(i, local.get_rotation_quaternion())
