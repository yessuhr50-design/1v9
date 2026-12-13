extends RigidBody3D
## Punching-bag spring: torque pulls the bag back upright, so it wobbles after a bonk.

@export var stiffness := 90.0

func _integrate_forces(state: PhysicsDirectBodyState3D) -> void:
	var up := state.transform.basis.y
	var axis := up.cross(Vector3.UP)
	state.apply_torque(axis * stiffness)
