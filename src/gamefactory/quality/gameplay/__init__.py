"""
Autonomous Self-Healing Android Gameplay QA Subsystem
"""

from gamefactory.quality.gameplay.failure_detector import FailureRecord, GameplayFailureDetector
from gamefactory.quality.gameplay.failure_evidence import EvidenceBundleManager
from gamefactory.quality.gameplay.failure_fingerprint import FailureFingerprinter
from gamefactory.quality.gameplay.gameplay_assertions import AssertionResult, GameplayAssertionEngine
from gamefactory.quality.gameplay.gameplay_executor import GameplayExecutor, PhysicalDeviceEnforcementError
from gamefactory.quality.gameplay.gameplay_observer import GameplayObserver
from gamefactory.quality.gameplay.gameplay_qa_engine import AutonomousGameplayQAEngine
from gamefactory.quality.gameplay.gameplay_test_generator import GameplayTestCase, GameplayTestGenerator
from gamefactory.quality.gameplay.qa_report import QAReportGenerator
from gamefactory.quality.gameplay.regression_runner import RegressionRunner
from gamefactory.quality.gameplay.repair_executor import GameplayRepairExecutor
from gamefactory.quality.gameplay.repair_planner import GameplayRepairPlanner, RepairPlan, SourcePatch

__all__ = [
    "GameplayTestCase",
    "GameplayTestGenerator",
    "GameplayAssertionEngine",
    "AssertionResult",
    "GameplayObserver",
    "GameplayExecutor",
    "PhysicalDeviceEnforcementError",
    "FailureFingerprinter",
    "GameplayFailureDetector",
    "FailureRecord",
    "EvidenceBundleManager",
    "GameplayRepairPlanner",
    "RepairPlan",
    "SourcePatch",
    "GameplayRepairExecutor",
    "RegressionRunner",
    "QAReportGenerator",
    "AutonomousGameplayQAEngine"
]
