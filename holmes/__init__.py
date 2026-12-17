"""HOLMES - offline FGO team-composition planner for ZEROSAIL.

Planner only: it never spawns adb, never taps, never reads the live game,
never enters a measured window and never decides a card in-window. All
intelligence is offline. Objective O1 (expected damage per turn) was chosen
by the user on 2026-12-16; the validation gate is V1..V8.
"""

__version__ = "0.1.0"
