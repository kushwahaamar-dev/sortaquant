use std::fmt;

#[derive(Debug)]
pub enum Error {
    Parse(String),
    Config(String),
    /// A strategy or queue rule named in the contract but not built yet.
    NotBuilt(&'static str),
}

pub type Result<T> = std::result::Result<T, Error>;

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Parse(text) => write!(f, "cannot read input: {text}"),
            Error::Config(text) => write!(f, "bad configuration: {text}"),
            Error::NotBuilt(what) => write!(f, "not built yet: {what}"),
        }
    }
}

impl std::error::Error for Error {}
