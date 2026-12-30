// Ad Guard Pilot Cedar Policy-as-Code (default-deny, forbid-wins)

// Permit read-only and Risk <= 2 actions for active principals within their tenant
permit(
    principal,
    action in [
        Action::"READ_CAMPAIGN_PACING",
        Action::"VALIDATE_BRIEF_NOMENCLATURE",
        Action::"ANALYZE_CPA_ANOMALY",
        Action::"REBALANCE_MICRO_BUDGET"
    ],
    resource
)
when {
    context.tenant_match == true &&
    context.risk_tier <= 2
};

// Permit Risk >= 3 mutating actions ONLY for authorized reviewers with verified HITL approval
permit(
    principal,
    action in [
        Action::"PROPOSE_BUDGET_SHIFT",
        Action::"EXECUTE_MEDIA_BUY"
    ],
    resource
)
when {
    principal.role in ["controller", "admin"] &&
    context.tenant_match == true &&
    context.hitl_approved == true &&
    context.policy_hash_match == true
};

// Forbid-wins: Unconditionally block any Risk >= 3 action without HITL approval
forbid(
    principal,
    action,
    resource
)
when {
    context.risk_tier >= 3 &&
    context.hitl_approved == false
};

// Forbid-wins: Unconditionally block cross-tenant access
forbid(
    principal,
    action,
    resource
)
when {
    context.tenant_match == false
};
