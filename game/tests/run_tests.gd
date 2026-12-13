extends SceneTree
## Headless gameplay tests. Run:
##   godot --headless --fixed-fps 60 --path game -s tests/run_tests.gd
## Exits with code 0 when everything passes.

var failures := 0
var passes := 0

func check(cond: bool, what: String) -> void:
	if cond:
		passes += 1
		print("  PASS ", what)
	else:
		failures += 1
		print("  FAIL ", what)

func frames(n: int) -> void:
	for i in n:
		await physics_frame

func new_lobby(local: bool, bots: int) -> Lobby:
	var l: Lobby = load("res://scenes/main.tscn").instantiate()
	l.spawn_local_player = local
	l.start_bots = bots
	root.add_child(l)
	await frames(2)
	return l

func teleport(c: Contestant, p: Vector3) -> void:
	c.global_position = p
	c.velocity = Vector3.ZERO

func _initialize() -> void:
	print("== hub")
	var l := await new_lobby(true, 0)
	var hub := l.hub
	check(hub.get_markers("spawn").size() == 8, "8 spawn markers, sorted by slot")
	check(hub.marker_extra(hub.get_markers("spawn")[0], "slot") == 1.0, "spawn slot 1 first")
	check(hub.get_markers("vote_zone").size() == 3, "3 vote zones")
	check(hub.get_markers("paint_bucket").size() == 8, "8 paint buckets")
	check(hub.props.size() == 18, "18 physics props (button stays kinematic): %d" % hub.props.size())
	check(hub.ready_button != null and hub.screen != null, "ready button + screen found")
	check(hub.curtains.size() == 3, "3 door curtains")

	print("== contestant")
	var me: Contestant = l.players[1]
	me.get_node("PlayerInput").set_physics_process(false)   # tests drive the controls directly
	await frames(30)
	check(me.is_on_floor(), "player lands on the floor")
	check(me.global_position.y > -0.05 and me.global_position.y < 0.4, "player floor height %.2f" % me.global_position.y)
	check(me.skeleton.get_bone_count() == 25, "25 Mixamo bones")
	me.move_input = Vector2(0, 1)
	me.move_basis = Basis.IDENTITY
	var start := me.global_position
	await frames(30)
	me.move_input = Vector2.ZERO
	check(me.global_position.z < start.z - 1.0, "walks forward (-Z) %.2f m" % (start.z - me.global_position.z))
	check(me.facing.z.dot(Vector3.FORWARD) > 0.9, "model turns to face walk direction")
	var arm := me.skeleton.get_bone_pose_rotation(me.skeleton.find_bone("mixamorig_LeftArm"))
	check(not arm.is_equal_approx(Quaternion.IDENTITY), "procedural animation poses arms")
	me.set_face("love")
	check(me._face_mat.albedo_texture.resource_path.ends_with("love.png"), "face swap")
	me.set_cosmetic("traffic_cone")
	await frames(2)
	var hat_y: float = me._hat.global_position.y - me.global_position.y
	check(hat_y > 1.3 and hat_y < 1.75, "hat sits on head (%.2f m up)" % hat_y)

	print("== lobby zones")
	var vote_ffa: Node3D
	for m in hub.get_markers("vote_zone"):
		if hub.marker_extra(m, "mode") == "2v2":
			teleport(me, m.global_position + Vector3.UP * 0.2)
	await frames(5)
	check(me.vote == "2v2", "standing on the 2v2 pad votes 2v2")
	for m in hub.get_markers("paint_bucket"):
		if hub.marker_extra(m, "color_name") == "Teal":
			teleport(me, m.global_position + Vector3(0.7, 0.3, 0))
	await frames(5)
	check(me.suit_name == "Teal" and me._suit_mat.albedo_color.is_equal_approx(Color("#2EC4B6")), "teal bucket paints suit")
	teleport(me, hub.get_markers("wardrobe")[0].global_position + Vector3.UP * 0.2)
	await frames(3)
	var hat_before := me.cosmetic
	check(l.interact(me) == "cosmetic" and me.cosmetic != hat_before, "wardrobe swaps hat")
	teleport(me, hub.get_markers("mirror")[0].global_position + Vector3.UP * 0.2)
	await frames(3)
	check(l.interact(me) == "face", "mirror swaps face")
	var tramp: Node3D = hub.get_markers("trampoline")[0]
	teleport(me, tramp.global_position + Vector3.UP * 0.5)
	var peak := 0.0
	for i in 90:
		await physics_frame
		peak = max(peak, me.global_position.y)
	check(peak > 3.0, "trampoline bounces (peak %.1f m)" % peak)
	var pit: Node3D = hub.get_markers("ball_pit")[0]
	teleport(me, pit.global_position + Vector3.UP * 0.5)
	await frames(30)
	check(me.in_ball_pit, "ball pit slows you down")

	print("== seesaw")
	var plank: RigidBody3D
	for p in hub.props:
		if p.name == "SeesawPlank":
			plank = p
	var tilt0 := plank.global_rotation.z
	# stand on the high end (+X side is up: plank rests tilted down toward -X)
	teleport(me, plank.global_position + plank.global_basis.x * 1.7 + Vector3.UP * 1.2)
	await frames(90)
	check(abs(plank.global_rotation.z - tilt0) > 0.1, "seesaw tips under a contestant (%.2f rad)" % (plank.global_rotation.z - tilt0))
	check(plank.global_position.distance_to(Vector3(9.5, 0.78, 6.8)) < 0.2, "seesaw stays on its hinge")

	print("== ready + countdown")
	check(not l.all_ready(), "a lone player can't start")
	var bot := l.add_bot()
	bot.get_node("Brain").queue_free()
	await frames(2)
	teleport(me, Vector3(0, 0.4, -0.95))
	await frames(5)
	check(l.interact(me) == "ready" and me.is_ready, "E at the button readies up")
	check(l.phase == "lobby", "no countdown until everyone's ready")
	l.set_ready(bot, true)
	await frames(2)
	check(l.phase == "countdown", "countdown starts when all ready")
	l.set_ready(bot, false)
	await frames(2)
	check(l.phase == "lobby", "un-ready cancels countdown")
	l.set_ready(bot, true)
	bot.vote = "1v1"
	me.vote = "1v1"
	await frames(int(Lobby.COUNTDOWN * 60) + 10)
	check(l.phase == "loading" and l.chosen_mode == "1v1", "countdown ends -> loading 1v1 (%s %s)" % [l.phase, l.chosen_mode])

	print("== vote rules")
	me.vote = "2v2"
	bot.vote = "2v2"
	check(l.winning_mode() != "2v2", "2v2 needs 4 players")
	me.vote = ""
	bot.vote = ""
	check(l.winning_mode() == "ffa", "no votes -> free-for-all")
	l.queue_free()
	await frames(2)

	print("== bots run a whole lobby on their own")
	var lb := await new_lobby(false, 4)
	var t := 0
	while lb.phase != "loading" and t < 60 * 120:
		await physics_frame
		t += 1
	check(lb.phase == "loading", "4 bots vote, ready up and start a match in %.1fs (ready %d/4)" % [t / 60.0, lb.ready_count()])
	var looks := {}
	for c in lb.players.values():
		looks[c.suit_name + c.cosmetic] = true
	for c in lb.players.values():
		var br: BotBrain = c.get_node("Brain")
		print("  bot %s: %s suit, %s, vote %s, ready %s, goal %s, at %s -> %s" % [c.display_name, c.suit_name, c.cosmetic,
				c.vote, c.is_ready, br.goal, c.global_position.snapped(Vector3.ONE * 0.1), br.target.snapped(Vector3.ONE * 0.1)])

	print("\n%d passed, %d failed" % [passes, failures])
	quit(1 if failures else 0)
