## MODIFIED Requirements

### Requirement: Optional stabilization in two passes
With `--estabilizar` (or its alias `--stabilize`), the stage SHALL analyze camera motion in a first pass and then apply the correction of the chosen strength together with the cleaning in a second pass. Without the option, no stabilization SHALL be applied.

#### Scenario: Stabilize enabled
- **WHEN** the user passes `--estabilizar suave`
- **THEN** the output exists and has the same resolution as the input

#### Scenario: Legacy alias
- **WHEN** the user passes `--stabilize`
- **THEN** the stabilization runs with the `normal` strength

#### Scenario: Stabilize disabled
- **WHEN** the option is omitted
- **THEN** only one pass runs and no motion analysis is performed
