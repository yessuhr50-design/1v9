extends SceneTree
## Renders a few views of the lobby to ../art/godot_shots/ (needs a display; use xvfb-run on servers).
##   godot --path game -s tests/screenshot.gd

var OUT := ProjectSettings.globalize_path("res://").path_join("../art/godot_shots/").simplify_path() + "/"

func shot(name: String) -> void:
	await process_frame
	await process_frame
	var img := root.get_viewport().get_texture().get_image()
	DirAccess.make_dir_recursive_absolute(OUT)
	img.save_png(OUT + name + ".png")
	print("saved ", name)

func _initialize() -> void:
	var l: Lobby = load("res://scenes/main.tscn").instantiate()
	l.start_bots = 6
	root.add_child(l)
	await process_frame
	await process_frame
	var me: Contestant = l.players[1]
	me.get_node("PlayerInput").set_physics_process(false)
	me.set_cosmetic("propeller_beanie")
	me.set_face("grin")
	print("started")
	for i in 120:   # let the bots spread out and dress up
		await physics_frame
	var pi: PlayerInput = me.get_node("PlayerInput")
	pi.yaw = PI
	pi.pitch = -0.25
	await shot("01_player_view")
	# free camera views
	var cam := Camera3D.new()
	root.add_child(cam)
	cam.current = true
	cam.fov = 60
	cam.look_at_from_position(Vector3(0, 9, 13), Vector3(0, 0.5, -1))
	await shot("02_overview")
	for i in 300:
		await physics_frame
	cam.look_at_from_position(Vector3(-4, 3.2, 3.5), Vector3(-7.5, 1, -6.5))
	await shot("03_vote_doors")
	cam.look_at_from_position(Vector3(3.2, 2.2, 3.4), Vector3(0, 1, 0))
	await shot("04_ready_button")
	# close-up of a few contestants lined up
	var i := 0
	for c in l.players.values():
		if c.has_node("Brain"):
			c.get_node("Brain").queue_free()
		c.move_input = Vector2.ZERO
		c.global_position = Vector3(-3.2 + i * 0.9, 0.3, 5.5)
		c.velocity = Vector3.ZERO
		c.facing = Basis.IDENTITY
		c.set_face(Contestant.FACES[(i * 3 + 1) % Contestant.FACES.size()])
		c.set_cosmetic(Contestant.COSMETICS[(i * 2 + 1) % Contestant.COSMETICS.size()])
		i += 1
	for k in 40:
		await physics_frame
	cam.look_at_from_position(Vector3(-0.05, 1.6, 9.6), Vector3(-0.05, 0.95, 5.5))
	await shot("05_lineup")
	quit()
