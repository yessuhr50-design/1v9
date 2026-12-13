class_name Hub
extends Node3D
## Loads hub.glb and converts its naming convention into gameplay nodes:
##   STATIC_*  -> StaticBody3D with trimesh collision (ball pit balls get none)
##   PROP_*    -> RigidBody3D with convex collision (seesaw = hinge, bop bag = spring)
##   MARK_*    -> kept as Node3D; collected into `markers` by hub_role (read from glTF extras)

const BopBag := preload("res://scripts/bop_bag.gd")
const HUB_SCENE := preload("res://assets/hub/hub.glb")

const LAYER_WORLD := 1
const LAYER_PROPS := 2
const LAYER_PLAYERS := 4

var markers := {}          # hub_role -> Array[Node3D]
var props: Array[RigidBody3D] = []
var ready_button: MeshInstance3D
var screen: MeshInstance3D
var curtains := {}         # mode -> MeshInstance3D (door curtain)

func _ready() -> void:
	var inst: Node3D = HUB_SCENE.instantiate()
	inst.name = "Level"
	add_child(inst)
	for n in inst.find_children("*", "", true, false):
		var nm := String(n.name)
		if nm.begins_with("MARK_"):
			var ex: Dictionary = n.get_meta("extras", {})
			var role: String = ex.get("hub_role", "")
			if not markers.has(role):
				markers[role] = []
			markers[role].append(n)
		elif nm.begins_with("STATIC_") and n is MeshInstance3D:
			_make_static(n)
		elif nm.begins_with("PROP_") and n is MeshInstance3D:
			_make_prop(n)
	if markers.has("spawn"):
		markers["spawn"].sort_custom(func(a, b): return a.get_meta("extras")["slot"] < b.get_meta("extras")["slot"])

func _make_static(mi: MeshInstance3D) -> void:
	var nm := String(mi.name)
	if nm == "STATIC_Screen":
		screen = mi
	if nm.begins_with("STATIC_Door_"):
		curtains[nm.trim_prefix("STATIC_Door_")] = mi
	if nm.begins_with("STATIC_BallPitBalls") or nm in ["STATIC_Screen", "STATIC_StageLights", "STATIC_OnAir"]:
		return  # decoration only: players sink into the pit balls
	mi.create_trimesh_collision()
	for c in mi.get_children():
		if c is StaticBody3D:
			c.collision_layer = LAYER_WORLD
			c.collision_mask = 0

func _make_prop(mi: MeshInstance3D) -> void:
	var ex: Dictionary = mi.get_meta("extras", {})
	var role: String = ex.get("hub_role", "physics_prop")
	if role == "ready_button":
		ready_button = mi
		return  # animated by the lobby, collides through the podium
	var body: RigidBody3D = BopBag.new() if role == "spring_prop" else RigidBody3D.new()
	body.name = String(mi.name).trim_prefix("PROP_")
	body.collision_layer = LAYER_PROPS
	body.collision_mask = LAYER_WORLD | LAYER_PROPS | LAYER_PLAYERS
	var parent := mi.get_parent()
	var xf := mi.global_transform
	parent.add_child(body)
	body.global_transform = xf
	mi.reparent(body, false)
	mi.transform = Transform3D.IDENTITY
	var shape := CollisionShape3D.new()
	shape.shape = mi.mesh.create_convex_shape(true, true)
	body.add_child(shape)
	var aabb := mi.get_aabb()
	body.mass = clamp(aabb.get_volume() * 60.0, 0.3, 25.0)
	var mat := PhysicsMaterial.new()
	mat.bounce = 0.3
	mat.friction = 0.8
	body.physics_material_override = mat
	if String(mi.name).begins_with("PROP_BeachBall"):
		mat.bounce = 0.75
		body.mass = 0.4
		body.linear_damp = 0.2
	match role:
		"hinge_prop":   # seesaw plank, pivots about its long axis' perpendicular (local Z)
			body.mass = 12.0
			body.collision_mask = LAYER_PROPS | LAYER_PLAYERS   # no fighting with its own base
			body.angular_damp = 1.0
			var j := HingeJoint3D.new()
			j.name = "Pivot"
			parent.add_child(j)
			j.global_transform = Transform3D(Basis.IDENTITY, xf.origin)
			j.node_a = j.get_path_to(body)
			j.set_flag(HingeJoint3D.FLAG_USE_LIMIT, true)
			j.set_param(HingeJoint3D.PARAM_LIMIT_LOWER, deg_to_rad(-14.0))
			j.set_param(HingeJoint3D.PARAM_LIMIT_UPPER, deg_to_rad(14.0))
		"spring_prop":  # bop bag: fixed in place, wobbles back upright
			body.mass = 6.0
			body.axis_lock_linear_x = true
			body.axis_lock_linear_y = true
			body.axis_lock_linear_z = true
			body.axis_lock_angular_y = true
			body.center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
			body.center_of_mass = Vector3(0, 0.1, 0)
			body.angular_damp = 0.6
	props.append(body)

func get_markers(role: String) -> Array:
	return markers.get(role, [])

func marker_extra(m: Node3D, key: String, default = null):
	return m.get_meta("extras", {}).get(key, default)
