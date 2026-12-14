class_name MeshBuilder
extends RefCounted
## Merges many primitive shapes into one ArrayMesh with per-shape vertex colours, so a whole character, tree or kart is one draw call.

var _vertices := PackedVector3Array()
var _normals := PackedVector3Array()
var _colors := PackedColorArray()
var _indices := PackedInt32Array()


func add_mesh(mesh: Mesh, colour: Color, position: Vector3 = Vector3.ZERO, rotation_degrees: Vector3 = Vector3.ZERO, scale: Vector3 = Vector3.ONE) -> MeshBuilder:
	var arrays: Array = mesh.get_mesh_arrays()
	var source_vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var source_normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var source_indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var basis := Basis.from_euler(rotation_degrees * (PI / 180.0)).scaled(scale)
	var normal_basis: Basis = basis.inverse().transposed()
	var offset: int = _vertices.size()
	for i in source_vertices.size():
		_vertices.append(basis * source_vertices[i] + position)
		_normals.append((normal_basis * source_normals[i]).normalized())
		_colors.append(colour)
	for index in source_indices:
		_indices.append(index + offset)
	return self


func box(size: Vector3, colour: Color, position: Vector3 = Vector3.ZERO, rotation_degrees: Vector3 = Vector3.ZERO) -> MeshBuilder:
	var mesh := BoxMesh.new()
	mesh.size = size
	return add_mesh(mesh, colour, position, rotation_degrees)


func sphere(radius: float, colour: Color, position: Vector3 = Vector3.ZERO, scale: Vector3 = Vector3.ONE, rings: int = 8, segments: int = 12) -> MeshBuilder:
	var mesh := SphereMesh.new()
	mesh.radius = radius
	mesh.height = radius * 2.0
	mesh.radial_segments = segments
	mesh.rings = rings
	return add_mesh(mesh, colour, position, Vector3.ZERO, scale)


func cylinder(top: float, bottom: float, height: float, colour: Color, position: Vector3 = Vector3.ZERO, rotation_degrees: Vector3 = Vector3.ZERO, segments: int = 10) -> MeshBuilder:
	var mesh := CylinderMesh.new()
	mesh.top_radius = top
	mesh.bottom_radius = bottom
	mesh.height = height
	mesh.radial_segments = segments
	mesh.rings = 1
	return add_mesh(mesh, colour, position, rotation_degrees)


func cone(radius: float, height: float, colour: Color, position: Vector3 = Vector3.ZERO, segments: int = 9) -> MeshBuilder:
	return cylinder(0.0, radius, height, colour, position, Vector3.ZERO, segments)


func capsule(radius: float, height: float, colour: Color, position: Vector3 = Vector3.ZERO, rotation_degrees: Vector3 = Vector3.ZERO) -> MeshBuilder:
	var mesh := CapsuleMesh.new()
	mesh.radius = radius
	mesh.height = height
	mesh.radial_segments = 10
	mesh.rings = 4
	return add_mesh(mesh, colour, position, rotation_degrees)


func build() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	if _vertices.is_empty():
		return mesh
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = _vertices
	arrays[Mesh.ARRAY_NORMAL] = _normals
	arrays[Mesh.ARRAY_COLOR] = _colors
	arrays[Mesh.ARRAY_INDEX] = _indices
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


func instance(material: Material, shadows: bool = true) -> MeshInstance3D:
	var node := MeshInstance3D.new()
	node.mesh = build()
	node.material_override = material
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return node
