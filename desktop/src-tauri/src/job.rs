//! Make child processes die with the shell, even if the shell crashes.
//!
//! Windows: the shell joins a job object that kills everything in it when the last handle closes
//! (the OS closes it when the process ends, however it ends). Unix: the engine runs in its own
//! process group (see `backend.rs`) and watches this process's pid.

#[cfg(windows)]
pub fn kill_children_on_exit() {
    use win32job::Job;

    let result = Job::create().and_then(|job| {
        let mut info = job.query_extended_limit_info()?;
        info.limit_kill_on_job_close();
        job.set_extended_limit_info(&mut info)?;
        job.assign_current_process()?;
        Ok(job)
    });
    match result {
        // Keep the handle open for the whole process lifetime; the OS closes it on exit.
        Ok(job) => std::mem::forget(job),
        Err(err) => eprintln!("job object unavailable, falling back to explicit stop: {err}"),
    }
}

#[cfg(not(windows))]
pub fn kill_children_on_exit() {}
