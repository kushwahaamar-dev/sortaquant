//! The change-point numbers written down in docs/brain-acceptance.md before the brain was tested.
//! Both fail for the first configuration; they stay here, ignored, so `cargo test -- --ignored` shows it.

use engine::brain::study::{synthetic_calm_alarms, synthetic_jump_reaction};

#[test]
#[ignore = "fails, see docs/brain-results.md"]
fn c1_calm_hours_raise_at_most_one_alarm_each() {
    let rate = synthetic_calm_alarms(20, 2026);
    assert!(rate <= 1.0, "{rate} alarm starts per calm hour");
}

#[test]
#[ignore = "fails, see docs/brain-results.md"]
fn c2_a_step_of_eight_standard_deviations_is_caught_within_three_seconds() {
    let share = synthetic_jump_reaction(8.0, 400, 2027);
    assert!(share >= 0.9, "{share}");
}
