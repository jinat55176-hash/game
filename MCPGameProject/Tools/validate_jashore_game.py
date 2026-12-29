"""Local, engine-independent checks for the Jashore prototype data and wiring.

This does not compile or playtest Unreal C++. Run with:
    python3 MCPGameProject/Tools/validate_jashore_game.py
"""

import json
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
SOURCE_DIR = PROJECT_DIR / "Source" / "MCPGameProject"


def main():
    mission_path = PROJECT_DIR / "Content" / "JashoreData" / "missions.json"
    landmark_path = REPO_ROOT / "jashore_city" / "data" / "landmarks.json"
    missions = json.loads(mission_path.read_text(encoding="utf-8"))["missions"]
    landmarks = json.loads(landmark_path.read_text(encoding="utf-8"))["heroes"]
    by_title = {entry.get("hero_title"): entry for entry in landmarks}
    expected = {
        "town_hall": "Town Hall",
        "sadar_hospital": "Sadar Hospital",
        "mm_college": "MM College",
        "municipal_park": "Municipal Park",
    }
    assert len(missions) == len(expected)
    for mission in missions:
        mission_id = mission["id"]
        source = by_title[expected[mission_id]]
        assert abs(mission["x"] - source["x"]) < 0.01
        assert abs(mission["y"] - source["y"]) < 0.01
        assert mission["radius_m"] > 0
        assert mission["reward"] > 0
    assert sum(mission["reward"] for mission in missions) == 700

    classes = (
        "JashoreCharacter",
        "JashoreGameModeBase",
        "JashoreHUD",
        "JashoreMissionComponent",
        "JashoreMissionMarker",
        "JashoreWorld",
    )
    for class_name in classes:
        for suffix in (".h", ".cpp"):
            path = SOURCE_DIR / (class_name + suffix)
            assert path.is_file(), path
            text = path.read_text(encoding="utf-8")
            assert text.count("{") == text.count("}"), path

    input_config = (PROJECT_DIR / "Config" / "DefaultInput.ini").read_text(encoding="utf-8")
    for binding in ("MoveForward", "MoveRight", "Turn", "LookUp", "Jump", "Sprint", "Interact"):
        assert binding in input_config, binding
    engine_config = (PROJECT_DIR / "Config" / "DefaultEngine.ini").read_text(encoding="utf-8")
    assert "GlobalDefaultGameMode=/Script/MCPGameProject.JashoreGameModeBase" in engine_config

    print("OK: 4 Jashore missions match supplied landmark coordinates; total reward 700")
    print("OK: 6 native class header/source pairs, input bindings and game mode config")
    print("NOTE: Unreal C++ compilation and Play In Editor remain required")


if __name__ == "__main__":
    main()
