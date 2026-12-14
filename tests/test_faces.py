"""FaceForge-style parametric heads (UV-grid mesh, not sphere stacks)."""

from gamefactory.content.characters.face import (
    BOTTOM_STYLES,
    DEFAULT_FACIAL_PARAMETERS,
    FACIAL_REGIONS,
    TOP_STYLES,
    build_head_mesh,
    generate_face,
    mesh_segments_for_quality,
    normalize_mesh_quality,
    pick_outfit,
    place_town_people,
)
from gamefactory.content.worldgen.rng import SeededRNG


def test_canonical_param_count_is_huge():
    total = sum(len(v) for v in DEFAULT_FACIAL_PARAMETERS.values())
    assert total >= 80
    assert set(DEFAULT_FACIAL_PARAMETERS) == set(FACIAL_REGIONS)


def test_mesh_quality_aliases():
    assert normalize_mesh_quality("town") == "normal"
    assert normalize_mesh_quality("normal") == "normal"
    assert normalize_mesh_quality("hero") == "hero"
    assert mesh_segments_for_quality("normal") == (40, 32)
    assert mesh_segments_for_quality("hero") == (56, 44)


def test_head_mesh_is_continuous_uv_grid_not_spheres():
    mesh = build_head_mesh(DEFAULT_FACIAL_PARAMETERS, segments_u=40, segments_v=32)
    assert mesh["vertex_count"] == 41 * 33
    assert mesh["triangle_count"] == 40 * 32 * 2
    assert mesh["quality"] == "normal"
    assert len(mesh["positions"]) == mesh["vertex_count"] * 3
    assert len(mesh["normals"]) == mesh["vertex_count"] * 3
    assert len(mesh["indices"]) == mesh["triangle_count"] * 3
    assert len(mesh["ao"]) == mesh["vertex_count"]
    assert len(mesh["lip_mask"]) == mesh["vertex_count"]
    # Manifold-ish: indices stay in range.
    assert max(mesh["indices"]) < mesh["vertex_count"]
    # Front of face should have cavity AO darker than crown.
    assert min(mesh["ao"]) < 0.9
    assert max(mesh["ao"]) >= 0.99


def test_hero_mesh_has_higher_triangle_budget_same_param_contract():
    normal = generate_face(seed=11, sex="female", mesh_quality="normal")
    hero = generate_face(seed=11, sex="female", mesh_quality="hero")
    assert normal["mesh_quality"] == "normal"
    assert hero["mesh_quality"] == "hero"
    assert normal["param_count"] == hero["param_count"] >= 80
    assert normal["mesh"]["triangle_count"] == 40 * 32 * 2 == 2560
    assert hero["mesh"]["triangle_count"] == 56 * 44 * 2 == 4928
    assert hero["mesh"]["vertex_count"] == 57 * 45
    assert hero["accessories"]["eye_detail"] == "hero"
    assert normal["accessories"]["eye_detail"] == "simple"
    # Same seed+sex but different quality → different mesh density (not sphere stacks).
    assert hero["mesh"]["triangle_count"] > normal["mesh"]["triangle_count"]


def test_head_mesh_landmarks_mirror_across_x():
    mesh = build_head_mesh(DEFAULT_FACIAL_PARAMETERS, segments_u=40, segments_v=32)
    lm = mesh["landmarks"]
    for pair in (("eye_l", "eye_r"), ("brow_l", "brow_r"), ("ear_l", "ear_r")):
        left, right = lm[pair[0]], lm[pair[1]]
        assert left[0] < 0.0 < right[0]
        assert abs(left[0] + right[0]) < 1e-3
        assert abs(left[1] - right[1]) < 1e-3
        assert abs(left[2] - right[2]) < 1e-3
    assert lm["eye_l"][1] < lm["brow_l"][1]
    assert abs(lm["ear_l"][0]) > abs(lm["eye_l"][0])


def test_generate_face_embeds_deformed_mesh_and_materials():
    face = generate_face(seed=7, sex="male", mesh_quality="town")  # alias → normal
    assert face["mesh_quality"] == "normal"
    assert face["param_count"] >= 80
    assert "mesh" in face and face["mesh"]["triangle_count"] == 2560
    assert "skin" in face["materials"] and "iris" in face["materials"]
    assert "landmarks" in face["mesh"]
    assert set(face["mesh"]["landmarks"]) >= {"eye_l", "eye_r", "brow_l", "brow_r"}
    other = generate_face(seed=99, sex="female", mesh_quality="normal")
    assert face["regions"]["nose"] != other["regions"]["nose"]
    assert face["mesh"]["positions"] != other["mesh"]["positions"]


def test_place_town_people_marks_few_heroes_rest_normal():
    buildings = [
        {"x": 0.0, "y": 0.0, "z": 0.0, "yaw": 0.0},
        {"x": 8.0, "y": 0.0, "z": 2.0, "yaw": 1.2},
        {"x": -6.0, "y": 0.0, "z": -4.0, "yaw": 0.5},
        {"x": 12.0, "y": 0.0, "z": -3.0, "yaw": -0.4},
        {"x": 3.0, "y": 0.0, "z": 9.0, "yaw": 1.0},
        {"x": -10.0, "y": 0.0, "z": 5.0, "yaw": 2.0},
        {"x": 5.0, "y": 0.0, "z": -8.0, "yaw": 0.2},
        {"x": -2.0, "y": 0.0, "z": 7.0, "yaw": -1.1},
    ]
    people = place_town_people(buildings, SeededRNG(1), count=32, hero_count=5)
    assert len(people) == 32
    heroes = [p for p in people if p.get("hero")]
    normals = [p for p in people if not p.get("hero")]
    assert len(heroes) == 5
    assert len(normals) == 27
    for h in heroes:
        assert h["face"]["mesh_quality"] == "hero"
        assert h["face"]["mesh"]["triangle_count"] == 4928
    for n in normals:
        assert n["face"]["mesh_quality"] == "normal"
        assert n["face"]["mesh"]["triangle_count"] == 2560
    # Deterministic: same seed → same hero ids.
    again = place_town_people(buildings, SeededRNG(1), count=32, hero_count=5)
    assert [p["id"] for p in again if p["hero"]] == [p["id"] for p in heroes]
    # Hard cap: asking for many heroes still yields at most MAX_TOWN_HEROES (5).
    capped = place_town_people(buildings, SeededRNG(2), count=28, hero_count=99)
    assert len(capped) == 28
    assert sum(1 for p in capped if p["hero"]) == 5
    # Param contract unchanged on both qualities.
    assert people[0]["face"]["param_count"] >= 80
    assert heroes[0]["face"]["param_count"] == normals[0]["face"]["param_count"]
    assert all("pose" in p for p in people)
    assert all("activity" in p for p in people)
    activities = {p["activity"] for p in people}
    assert activities & {"idle_stand", "talk", "watch", "work", "wave", "sit", "look_around"}
    assert len(activities) >= 3
    # Modular outfits: top/bottom styles + colors on every person.
    tops = set()
    bottoms = set()
    primaries = set()
    for p in people:
        o = p["outfit"]
        assert isinstance(o, dict)
        assert o["top_style"] in TOP_STYLES
        assert o["bottom_style"] in BOTTOM_STYLES
        assert o["accessory"] in ("none", "collar", "belt")
        assert len(o["primary"]) == 3 and len(o["secondary"]) == 3
        tops.add(o["top_style"])
        bottoms.add(o["bottom_style"])
        primaries.add(tuple(o["primary"]))
    assert len(tops) >= 3
    assert len(bottoms) >= 2
    assert len(primaries) >= 4


def test_pick_outfit_is_deterministic():
    a = pick_outfit(SeededRNG(42))
    b = pick_outfit(SeededRNG(42))
    c = pick_outfit(SeededRNG(43))
    assert a == b
    assert a != c
    assert a["top_style"] in TOP_STYLES
    assert a["bottom_style"] in BOTTOM_STYLES


def test_prepare_human_assets_copies_glb(tmp_path):
    from gamefactory.content.characters.humans import prepare_human_assets

    manifest = prepare_human_assets(tmp_path)
    assert manifest["count"] >= 1
    assert (tmp_path / "assets" / "humans" / "male.glb").is_file() or (
        tmp_path / "assets" / "humans" / "female.glb"
    ).is_file()
    assert manifest.get("fallback") or manifest.get("male") or manifest.get("female")
