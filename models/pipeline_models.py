# CloudFormation stack statuses
FAILED_STATUSES = {"CREATE_FAILED", "DELETE_FAILED", "UPDATE_FAILED",
                   "ROLLBACK_FAILED", "UPDATE_ROLLBACK_FAILED", "IMPORT_ROLLBACK_FAILED"}

ROLLBACK_STATUSES = {"ROLLBACK_IN_PROGRESS", "ROLLBACK_COMPLETE", "ROLLBACK_FAILED",
                     "UPDATE_ROLLBACK_IN_PROGRESS", "UPDATE_ROLLBACK_COMPLETE", 
                     "UPDATE_ROLLBACK_FAILED", "IMPORT_ROLLBACK_IN_PROGRESS",
                     "IMPORT_ROLLBACK_COMPLETE", "IMPORT_ROLLBACK_FAILED"}

# Environment keywords for detection
ENVIRONMENT_KEYWORDS = [
    ('PERSONAL-SCAFFOLDING', ['personalscaffolding', 'personal-scaffolding', 'personal_scaffolding']),
    ('ONE-BOX-PROD', ['one-box-prod', 'oneboxprod', 'one_box_prod']),
    ('BETA', ['beta', 'b-', '-beta-', 'beta-', '/beta/', ':beta:']),
    ('GAMMA', ['gamma', 'g-', '-gamma-', 'gamma-', '/gamma/', ':gamma:']),
    ('ALPHA', ['alpha', 'a-', '-alpha-', 'alpha-', '/alpha/', ':alpha:']),
    ('DEV', ['development', '-dev-', '/dev/', ':dev:']),
    ('TEST', ['test', 'testing', 't-', '-test-', 'test-', '/test/', ':test:']),
    ('PROD', ['prod-', 'prod', 'production', 'p-', '-prod-', '/prod/', ':prod:'])
]
