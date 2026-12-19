# Isolate a test before startup

Reading source is different from importing it. Collection, plugins, startup hooks and teardown can all have effects before or after an assertion. A temporary directory alone is **not** a sandbox.

1. Define the exact artifact, command, working directory, inputs, environment, limits and expected result. Trace imports, global initialization, helpers, child processes and error paths. Include reachable files, credentials, sockets, services, network, caches and databases.
2. Choose containment for the most powerful reachable operation. Use an approved isolated environment with synthetic fixtures, no live mounts or credentials and no route to production services. Set private working, home, temporary and cache locations **before** starting the interpreter. Check what is actually blocked, not just which variables are set. If you cannot demonstrate isolation, stop and hand the case to the authorized test owner.
3. Start with static inspection and the cheapest relevant control. In containment, verify allowed and denied effects against disposable stand-ins, then run the smallest case that exercises the real entry point. Compare expected and observed output and check for unexpected effects independently.
4. On an unexpected effect, stop. Preserve safe first-failure evidence, artifact identity, command, limits and observed state. Confirm termination and reconcile possible effects before retrying. Identify the cause and the change that can remove it. A longer timeout alone is not a diagnosis.

**Example:** A report preview may initialize a real mail client during import. Substituting a fake recipient inside the test body is too late. Isolate the process before startup or do not launch it.

These instructions provide no containment and no authority to run tests, install dependencies, restore data or deploy.
