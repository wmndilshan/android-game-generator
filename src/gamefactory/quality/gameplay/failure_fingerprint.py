"""Failure Fingerprinting - Generates normalized, reproducible failure fingerprints."""

import re


class FailureFingerprinter:
    """
    Creates normalized, stable fingerprints for gameplay QA failures.
    Example: GAME_STATE_FAILURE:enemy_damage:expected_enemy_hp_decreased:observed_no_combat_telemetry
    """

    @staticmethod
    def normalize_token(text: str) -> str:
        if not text:
            return "none"
        norm = text.lower().strip()

        if "/scripts/" in norm:
            norm = "scripts/" + norm.split("/scripts/", 1)[1]
        elif "/" in norm:
            norm = norm.split("/")[-1]

        norm = re.sub(r'0x[0-9a-fA-F]+', '<addr>', norm)
        norm = re.sub(r'pid[_=:\s]*\d+', 'pid', norm)
        norm = re.sub(r'ts[_=:\s]*\d+', 'ts', norm)
        norm = re.sub(r'\d{8,14}', '<ts>', norm)
        norm = re.sub(r'[a-z0-9]{14,32}', '<id>', norm)
        norm = re.sub(r'\b\d+\b', '<num>', norm)
        norm = re.sub(r'[\s\-_]+', '_', norm)
        norm = re.sub(r'[^a-z0-9_:<>]', '', norm)
        return norm[:70].strip('_')

    @classmethod
    def generate(
        cls,
        failure_type: str,
        test_id: str,
        expected: str,
        observed: str,
        probable_component: str = ""
    ) -> str:
        f_type = cls.normalize_token(failure_type).upper()
        t_id = cls.normalize_token(test_id)
        exp = cls.normalize_token(expected)
        obs = cls.normalize_token(observed)

        fingerprint = f"{f_type}:{t_id}:{exp}:{obs}"
        if probable_component:
            comp = cls.normalize_token(probable_component)
            fingerprint += f":{comp}"
        return fingerprint
