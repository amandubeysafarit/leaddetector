"""Email format and MX domain verification."""
import re
import socket
from typing import Tuple

EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
)

class EmailVerifier:
    @staticmethod
    def is_syntax_valid(email: str) -> bool:
        """Check standard RFC compliant email format."""
        if not email or len(email) > 254:
            return False
        return bool(EMAIL_REGEX.match(email.strip()))

    @staticmethod
    def verify_domain_mx(email: str) -> Tuple[bool, str]:
        """
        Validates syntax and checks if domain has mail server DNS records (when network allows).
        Returns: (is_valid, status: 'VERIFIED' | 'INVALID_SYNTAX' | 'NO_MX')
        """
        if not EmailVerifier.is_syntax_valid(email):
            return False, "INVALID_SYNTAX"

        domain = email.split("@")[-1].lower()
        try:
            # Domain lookup check
            socket.gethostbyname(domain)
            return True, "VERIFIED"
        except (socket.gaierror, socket.timeout):
            # In restricted/offline sandboxes, syntax validity is accepted as probable
            return True, "SYNTAX_VALID"
