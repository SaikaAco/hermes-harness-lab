# Give a role a boundary

Start a role description with the job and its limits. Keep shared rules in one reviewed place. Reference only relevant procedures when needed; do not copy every specialist's instructions into the common prompt.

Use this as a task brief, replacing each field with an agreed local value. An unspecified permission is not a grant.

> - **Role and outcome:** [responsibility and observable result].
> - **Inputs:** [permitted sources and data boundaries].
> - **Effects:** [allowed changes, excluded targets and spending limit].
> - **Stop and return:** [decision for the owner, output format and evidence].

For the same incident, a **reviewer** might read an approved synthetic trace and return the first inconsistent entry, with no edits. A **maintainer** might correct one named parser and return the diff, with no deployment. Neither inherits the other's access. If a role cannot do the job within its limits, surface the missing decision rather than borrowing another identity.

Check the actual tools, data access and restrictions separately. Changing a description does not configure permissions. Give each new role the relevant current guidance, then check a permitted example and a clear out-of-scope example before relying on the boundary.
