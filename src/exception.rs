// Copyright (c) 2018-2023, agnos.ai UK Ltd, all rights reserved.
//---------------------------------------------------------------

use {rdfox_sys::CException, std::panic::catch_unwind};

/// Runs an RDFox C API call and turns the `CException` it may return into
/// an [`ekg_error::Error`].
pub(crate) fn handle<F>(action: &str, f: F) -> Result<(), ekg_error::Error>
where F: FnOnce() -> *const CException + std::panic::UnwindSafe {
    let result = catch_unwind(|| {
        let c_exception = f();
        if c_exception.is_null() {
            Ok(())
        } else {
            // SAFETY: RDFox returned a non-null pointer to a valid exception.
            let c_exception = unsafe { &*c_exception };
            Err(ekg_error::Error::Exception {
                action:  action.to_string(),
                message: format!("{c_exception}").replace("RDFoxException: ", ""),
            })
        }
    });
    match result {
        Ok(res) => res,
        Err(err) => panic!("RDFox panicked while {action}: {err:?}"),
    }
}

#[macro_export]
macro_rules! database_call {
    ($function:expr) => {{
        $crate::exception::handle(
            "unknown database action",
            core::panic::AssertUnwindSafe(|| unsafe { $function }),
        )
    }};
    ($action:expr, $function:expr) => {{
        tracing::trace!(
            target: ekg_util::log::LOG_TARGET_DATABASE,
            "{}",
            $action
        );
        $crate::exception::handle(
            $action,
            core::panic::AssertUnwindSafe(|| unsafe { $function }),
        )
    }};
}
