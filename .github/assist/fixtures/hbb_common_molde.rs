// Dublê do crate hbb_common para o harness de test_marca.py (test_regras_do_teclado_em_rust): so o que o
// modulo input_source usa (SessionID e a macro de log). Nao e codigo do app.
#![allow(unused)]
pub type SessionID = u128;
#[macro_export]
macro_rules! error {
    ($($t:tt)*) => {{ let _ = format_args!($($t)*); }};
}
pub mod log {
    pub use crate::error;
}
