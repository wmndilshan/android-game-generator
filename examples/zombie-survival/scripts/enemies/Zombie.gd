extends Node

var health: int = 40


func take_damage(amount: int) -> void:
	health -= amount
