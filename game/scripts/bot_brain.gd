class_name BotBrain
extends Node
## Couch-gremlin AI for filling the lobby: picks a look, wanders to toys, votes, readies up.

var contestant: Contestant
var lobby: Node
var rng := RandomNumberGenerator.new()
var target := Vector3.ZERO
var goal := ""             # paint | wardrobe | vote | ready | wander | toy
var plan: Array[String] = []
var _wait := 0.0
var _stuck := 0.0
var _last_pos := Vector3.ZERO
var _vote_mode := ""
var _detour := Vector3.ZERO
var _detour_time := 0.0

func _ready() -> void:
	contestant = get_parent()
	rng.randomize()
	if rng.randf() < 0.7: plan.append("paint")
	if rng.randf() < 0.6: plan.append("wardrobe")
	if rng.randf() < 0.5: plan.append("toy")
	plan.append("vote")
	plan.append("ready")
	plan.append("wander")
	_vote_mode = ["1v1", "2v2", "ffa"][rng.randi() % 3]
	contestant.set_face(["happy", "grin", "smug", "derp", "determined", "neutral"][rng.randi() % 6])
	_next()

func _next() -> void:
	if plan.is_empty():
		if contestant.vote == "":
			plan.append("vote")
		if not contestant.is_ready:
			plan.append("ready")
		plan.append("wander" if rng.randf() < 0.7 else "toy")
	goal = plan.pop_front()
	var hub: Hub = lobby.hub
	match goal:
		"paint":
			target = _pick(hub.get_markers("paint_bucket")).global_position
		"wardrobe":
			target = _pick(hub.get_markers("wardrobe")).global_position + Vector3(rng.randf_range(-0.5, 0.5), 0, rng.randf_range(-1.5, 1.5))
		"vote":
			for m in hub.get_markers("vote_zone"):
				if hub.marker_extra(m, "mode") == _vote_mode:
					target = m.global_position + Vector3(rng.randf_range(-0.6, 0.6), 0, rng.randf_range(-0.6, 0.6))
		"ready":
			if contestant.is_ready:
				_next()
				return
			target = Vector3(rng.randf_range(-1, 1), 0, rng.randf_range(-1, 1)).normalized() * 0.95
		"toy":
			var toys := hub.get_markers("trampoline") + hub.get_markers("ball_pit")
			target = _pick(toys).global_position
		_:
			target = Vector3(rng.randf_range(-10, 10), 0, rng.randf_range(-5, 6))
	_wait = 0.0

func _pick(a: Array) -> Node3D:
	return a[rng.randi() % a.size()]

func _physics_process(delta: float) -> void:
	if contestant.is_flopped():
		contestant.move_input = Vector2.ZERO
		return
	_detour_time -= delta
	var to := (_detour if _detour_time > 0.0 else target) - contestant.global_position
	to.y = 0
	if _detour_time > 0.0 and to.length() < 0.5:
		_detour_time = 0.0
	var reach := 1.0 if goal in ["paint", "ready"] else 0.7
	contestant.talking = rng.randf() < 0.002 or (contestant.talking and rng.randf() > 0.01)
	if _wait > 0.0:
		_wait -= delta
		contestant.move_input = Vector2.ZERO
		if goal == "toy" and contestant.is_on_floor() and rng.randf() < 0.05:
			contestant.wants_jump = true
		if _wait <= 0.0:
			_next()
		return
	if to.length() < reach and _detour_time <= 0.0:
		_arrive()
		return
	var d := to.normalized()
	contestant.move_basis = Basis.IDENTITY
	contestant.move_input = Vector2(d.x, -d.z)
	contestant.wants_run = to.length() > 6.0
	# unstick: jump, then sidestep
	_stuck = _stuck + delta if contestant.global_position.distance_to(_last_pos) < 0.02 else 0.0
	_last_pos = contestant.global_position
	if _stuck > 0.4 and contestant.is_on_floor():
		contestant.wants_jump = true
		var side := Vector3(-d.z, 0, d.x) * (1.0 if rng.randf() < 0.5 else -1.0)
		_detour = contestant.global_position + side * 1.5 - d * 0.5
		_detour_time = 1.2
		_stuck = 0.0
	if rng.randf() < 0.0015:
		contestant.wants_jump = true

func _arrive() -> void:
	contestant.move_input = Vector2.ZERO
	match goal:
		"wardrobe":
			for i in rng.randi_range(1, 6):
				contestant.next_cosmetic()
			_wait = rng.randf_range(0.5, 1.5)
		"ready":
			if lobby.interact(contestant) != "ready":
				plan.push_front("ready")   # missed the button: go around again
			_wait = rng.randf_range(0.3, 1.0)
		"vote":
			if contestant.vote != _vote_mode:
				plan.push_front("vote")
			_wait = rng.randf_range(0.4, 1.2)
		"toy":
			_wait = rng.randf_range(2.0, 4.0)
		"wander":
			_wait = rng.randf_range(0.5, 3.0)
			if rng.randf() < 0.15:
				contestant.flop()
		_:
			_wait = rng.randf_range(0.4, 1.2)
