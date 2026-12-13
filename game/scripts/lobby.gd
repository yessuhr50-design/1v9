class_name Lobby
extends Node3D
## The Green Room: pre-game hub. Owns players, votes, ready state and the countdown.
## All game rules go through `players` keyed by peer id, so networking can sit on top later.

signal mode_chosen(mode: String)

const ContestantScene := preload("res://scripts/contestant.gd")
const MODES := ["1v1", "2v2", "ffa"]
const MODE_NAMES := {"1v1": "1 v 1", "2v2": "2 v 2", "ffa": "FREE-FOR-ALL"}
const COUNTDOWN := 5.0
const MAX_PLAYERS := 8
const BOT_NAMES := ["Gloop", "Mr. Fridge", "Toastie", "Wobbler", "Big Sock", "Nugget", "Pebble", "Dr. Bean",
		"Crumb", "Mayo", "Sprout", "Lil Microwave"]

@export var spawn_local_player := true
@export var start_bots := 3

var hub: Hub
var players := {}            # id -> Contestant
var local_id := 1
var phase := "lobby"         # lobby | countdown | loading
var countdown := 0.0
var chosen_mode := ""
var hud: Hud
var screen_label: Label3D
var _next_bot_id := 100
var _button_squish := 0.0
var _rng := RandomNumberGenerator.new()

func _ready() -> void:
	_rng.randomize()
	_build_environment()
	hub = Hub.new()
	hub.name = "Hub"
	add_child(hub)
	_build_screen()
	hud = Hud.new()
	hud.lobby = self
	add_child(hud)
	if spawn_local_player:
		var p := add_player(local_id, "You", false)
		var pi := PlayerInput.new()
		pi.name = "PlayerInput"
		p.add_child(pi)
		pi.interact_pressed.connect(func(): interact(p))
		pi.add_bot_pressed.connect(add_bot)
	for i in start_bots:
		add_bot()

# ------------------------------------------------------------------ players
func add_player(id: int, pname: String, bot: bool) -> Contestant:
	var slot := players.size()
	var spawns := hub.get_markers("spawn")
	var c: Contestant = ContestantScene.new()
	c.name = "P%d" % id
	c.display_name = pname
	c.is_bot = bot
	c.set_meta("id", id)
	var paints := hub.get_markers("paint_bucket")
	var pm: Node3D = paints[slot % paints.size()]
	c.suit_color = Color(hub.marker_extra(pm, "color"))
	c.suit_name = hub.marker_extra(pm, "color_name")
	var sp: Node3D = spawns[slot % spawns.size()]
	c.facing = Basis(Vector3.UP, sp.global_rotation.y)
	add_child(c)
	c.global_position = sp.global_position + Vector3(0, 0.1, 0)
	var tag := Label3D.new()
	tag.text = pname
	tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	tag.position.y = 2.05
	tag.font_size = 40
	tag.outline_size = 10
	tag.pixel_size = 0.004
	tag.no_depth_test = false
	c.add_child(tag)
	c.set_meta("tag", tag)
	players[id] = c
	return c

func add_bot() -> Contestant:
	if players.size() >= MAX_PLAYERS or phase == "loading":
		return null
	var id := _next_bot_id
	_next_bot_id += 1
	var used := players.values().map(func(p): return p.display_name)
	var pname: String = BOT_NAMES[(id - 100) % BOT_NAMES.size()]
	if pname in used:
		pname += " II"
	var c := add_player(id, pname, true)
	var brain := BotBrain.new()
	brain.name = "Brain"
	brain.lobby = self
	c.add_child(brain)
	_cancel_countdown()
	return c

func remove_player(id: int) -> void:
	if players.has(id):
		players[id].queue_free()
		players.erase(id)

# ------------------------------------------------------------------ interactions
func interact(c: Contestant) -> String:
	## E / click. Returns what happened (handy for tests and future netcode).
	if c.is_flopped() or phase == "loading":
		return ""
	c.reach()
	var pos := c.global_position
	var btn: Node3D = hub.get_markers("ready_button")[0]
	if _flat_dist(pos, btn.global_position) <= hub.marker_extra(btn, "radius", 1.2) + 0.3:
		set_ready(c, not c.is_ready)
		_button_squish = 1.0
		return "ready" if c.is_ready else "unready"
	for m in hub.get_markers("wardrobe"):
		if _flat_dist(pos, m.global_position) <= hub.marker_extra(m, "radius", 2.0):
			c.next_cosmetic()
			return "cosmetic"
	for m in hub.get_markers("mirror"):
		if _flat_dist(pos, m.global_position) <= hub.marker_extra(m, "radius", 1.2) + 0.4:
			c.next_face()
			return "face"
	# nothing nearby: bonk whoever is in front of you
	for other in players.values():
		if other == c:
			continue
		var to: Vector3 = other.global_position - pos
		if to.length() < 1.3 and c.facing.z.dot(to.normalized()) > 0.3:
			other.velocity += to.normalized() * 6.0 + Vector3.UP * 3.5
			if _rng.randf() < 0.35:
				other.flop()
			return "bonk"
	return "whiff"

func set_ready(c: Contestant, value: bool) -> void:
	c.is_ready = value
	if not value:
		_cancel_countdown()

func _cancel_countdown() -> void:
	if phase == "countdown":
		phase = "lobby"

# ------------------------------------------------------------------ per-frame rules
func _physics_process(delta: float) -> void:
	_update_zones()
	match phase:
		"lobby":
			if all_ready():
				phase = "countdown"
				countdown = COUNTDOWN
		"countdown":
			if not all_ready():
				_cancel_countdown()
			else:
				countdown -= delta
				if countdown <= 0.0:
					_start_match()

func _process(delta: float) -> void:
	_button_squish = move_toward(_button_squish, 0.0, delta * 4.0)
	if hub.ready_button:
		var s := 1.0 - 0.6 * sin(_button_squish * PI)
		hub.ready_button.scale = Vector3(1.0 + (1.0 - s) * 0.3, s, 1.0 + (1.0 - s) * 0.3)
	for c in players.values():
		var tag: Label3D = c.get_meta("tag")
		tag.modulate = Color("#8AC926") if c.is_ready else Color.WHITE
		tag.text = ("✔ " if c.is_ready else "") + c.display_name
	screen_label.text = screen_text()

func _update_zones() -> void:
	var pit: Node3D = hub.get_markers("ball_pit")[0]
	var tramp: Node3D = hub.get_markers("trampoline")[0]
	for c in players.values():
		var pos: Vector3 = c.global_position
		for m in hub.get_markers("vote_zone"):
			if _flat_dist(pos, m.global_position) <= hub.marker_extra(m, "radius", 1.5) and pos.y < 1.0:
				c.vote = hub.marker_extra(m, "mode")
		for m in hub.get_markers("paint_bucket"):
			if _flat_dist(pos, m.global_position) <= hub.marker_extra(m, "radius", 0.45) + 0.6:
				var col := Color(hub.marker_extra(m, "color"))
				if not c.suit_color.is_equal_approx(col):
					c.set_suit(col, hub.marker_extra(m, "color_name"))
		c.in_ball_pit = _flat_dist(pos, pit.global_position) <= hub.marker_extra(pit, "radius", 1.5) and pos.y < 0.9
		if c.is_on_floor() and c.velocity.y <= 0.1 and pos.y > tramp.global_position.y - 0.2 \
				and _flat_dist(pos, tramp.global_position) <= hub.marker_extra(tramp, "radius", 1.3):
			c.bounce(hub.marker_extra(tramp, "bounce", 14.0))
		if pos.y < -10.0:   # fell out of the world somehow
			c.global_position = hub.get_markers("spawn")[0].global_position + Vector3.UP
			c.velocity = Vector3.ZERO

func all_ready() -> bool:
	if players.size() < 2:
		return false
	for c in players.values():
		if not c.is_ready:
			return false
	return true

func ready_count() -> int:
	return players.values().filter(func(c): return c.is_ready).size()

func vote_counts() -> Dictionary:
	var counts := {"1v1": 0, "2v2": 0, "ffa": 0}
	for c in players.values():
		if counts.has(c.vote):
			counts[c.vote] += 1
	return counts

func winning_mode() -> String:
	## Most votes wins, ties are a coin flip, nobody voted -> free-for-all. 2v2 needs 4 players.
	var counts := vote_counts()
	if players.size() < 4:
		counts.erase("2v2")
	var best := -1
	var tied: Array[String] = []
	for m in counts:
		if counts[m] > best:
			best = counts[m]
			tied = [m]
		elif counts[m] == best:
			tied.append(m)
	if best <= 0:
		return "ffa"
	return tied[_rng.randi() % tied.size()]

func _start_match() -> void:
	phase = "loading"
	chosen_mode = winning_mode()
	var curtain: MeshInstance3D = hub.curtains.get(chosen_mode)
	if curtain:   # curtain lifts so everyone can see where they're going
		var t := create_tween()
		t.tween_property(curtain, "position:y", curtain.position.y + 4.0, 1.2).set_trans(Tween.TRANS_BACK)
		for c in curtain.get_children():
			if c is StaticBody3D:
				c.process_mode = Node.PROCESS_MODE_DISABLED
	mode_chosen.emit(chosen_mode)

func screen_text() -> String:
	match phase:
		"countdown":
			return "STARTING IN\n%d" % ceili(countdown)
		"loading":
			return "LOADING\n%s" % MODE_NAMES[chosen_mode]
	var v := vote_counts()
	return "1v1: %d    2v2: %d    FFA: %d\nREADY  %d / %d" % [v["1v1"], v["2v2"], v["ffa"], ready_count(), players.size()]

static func _flat_dist(a: Vector3, b: Vector3) -> float:
	return Vector2(a.x - b.x, a.z - b.z).length()

# ------------------------------------------------------------------ scene dressing
func _build_environment() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("#1B1530")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("#B8B0D8")
	env.ambient_light_energy = 0.55
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.glow_enabled = true
	env.glow_intensity = 0.4
	env.ssao_enabled = true
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-55, 25, 0)
	sun.light_energy = 1.1
	sun.light_color = Color("#FFF1DC")
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 40.0
	add_child(sun)
	# warm stage wash over the doors and a cool fill from the front
	for p in [[Vector3(-7, 5, -5), Color("#FF9E7A")], [Vector3(0, 5, -5), Color("#9CC8FF")], [Vector3(7, 5, -5), Color("#FFE08A")],
			[Vector3(-8, 3.5, 5), Color("#FFFFFF")], [Vector3(8, 3.5, 4), Color("#FFFFFF")]]:
		var l := OmniLight3D.new()
		l.position = p[0]
		l.light_color = p[1]
		l.light_energy = 1.4
		l.omni_range = 11.0
		add_child(l)

func _build_screen() -> void:
	screen_label = Label3D.new()
	screen_label.name = "ScreenText"
	screen_label.font_size = 64
	screen_label.outline_size = 16
	screen_label.pixel_size = 0.006
	screen_label.modulate = Color("#FFF6D5")
	screen_label.outline_modulate = Color("#1B1530")
	screen_label.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	add_child(screen_label)
	if hub.screen:
		# dark lower-third band over the screen art, text on top
		var a := hub.screen.global_transform * hub.screen.get_aabb()
		var band := MeshInstance3D.new()
		var q := QuadMesh.new()
		q.size = Vector2(a.size.x, a.size.y * 0.42)
		band.mesh = q
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = Color(0.08, 0.06, 0.16, 0.88)
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		band.material_override = m
		add_child(band)
		band.global_position = Vector3(a.get_center().x, a.position.y + q.size.y * 0.5, a.end.z + 0.02)
		screen_label.font_size = 96
		screen_label.pixel_size = 0.0045
		screen_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		screen_label.global_position = band.global_position + Vector3(0, 0, 0.02)
