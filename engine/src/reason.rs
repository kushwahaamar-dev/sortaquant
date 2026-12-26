//! Why a strategy quoted what it quoted. The page shows `sentence()` to people, so each one is plain English.

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Reason {
    QuotingBothSides,
    NotBuyingInventoryFull,
    NotSellingInventoryFull,
    Unwinding,
    FeedStale,
    WaitingForBook,
    OrderTooSmall,
    LeaderMovedPast,
    VolatilityHigh,
    RegimeUnsafe,
    RandomPause,
    WarmingUp,
}

impl Reason {
    pub const ALL: [Reason; 12] = [
        Reason::QuotingBothSides,
        Reason::NotBuyingInventoryFull,
        Reason::NotSellingInventoryFull,
        Reason::Unwinding,
        Reason::FeedStale,
        Reason::WaitingForBook,
        Reason::OrderTooSmall,
        Reason::LeaderMovedPast,
        Reason::VolatilityHigh,
        Reason::RegimeUnsafe,
        Reason::RandomPause,
        Reason::WarmingUp,
    ];

    pub fn sentence(self) -> &'static str {
        match self {
            Reason::QuotingBothSides => "Has an order to buy and an order to sell waiting at the best prices.",
            Reason::NotBuyingInventoryFull => {
                "Not buying, because another buy order would take it past the most it is allowed to hold."
            }
            Reason::NotSellingInventoryFull => {
                "Not selling, because another sell order would take it past the most it is allowed to owe."
            }
            Reason::Unwinding => "Selling off (or buying back) what it holds, paying the fee to do it right away.",
            Reason::FeedStale => "The price feed went quiet, so it has pulled its orders until fresh prices arrive.",
            Reason::WaitingForBook => "Waiting for the first prices of this pair.",
            Reason::OrderTooSmall => "The smallest order this pair accepts is bigger than the robot's order size.",
            Reason::LeaderMovedPast => {
                "The leading price on Binance.com has moved past one of its orders, so it pulled that order."
            }
            Reason::VolatilityHigh => "Prices are moving fast, so it is staying out until they calm down.",
            Reason::RegimeUnsafe => "The market looks like the kind where orders get picked off, so it is staying out.",
            Reason::RandomPause => "Sitting out on purpose, as a coin flip decided, to see what doing nothing earns.",
            Reason::WarmingUp => "Still collecting enough prices to judge the market.",
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[test]
    fn every_reason_has_its_own_plain_sentence() {
        let sentences: HashSet<&str> = Reason::ALL.iter().map(|r| r.sentence()).collect();
        assert_eq!(sentences.len(), Reason::ALL.len());
        for reason in Reason::ALL {
            let text = reason.sentence();
            assert!(text.ends_with('.') && text.len() > 20, "{reason:?}");
        }
    }

    #[test]
    fn the_list_covers_every_variant_in_order() {
        for (i, reason) in Reason::ALL.iter().enumerate() {
            assert_eq!(*reason as usize, i);
        }
        assert_eq!(Reason::WarmingUp as usize + 1, Reason::ALL.len());
        let json = serde_json::to_string(&Reason::NotBuyingInventoryFull).unwrap();
        assert_eq!(json, "\"not_buying_inventory_full\"");
    }
}
