"""Projection-local, fixed-principal authentication with explicit replacement."""
from dataclasses import dataclass, field

from refracto.ports import UserSession
from refracto.errors import call_external, CoreError


class SessionError(CoreError):
    """Safe, value-free authentication protocol diagnostic."""


@dataclass(frozen=True)
class SessionLease:
    user: str | None
    generation: int
    credentials: object = field(repr=False, metadata={"sensitive": True})


class SessionManager:
    def __init__(self, scenario, auth):
        self.scenario = scenario
        self.auth = auth
        self._principals = {}
        self._current = {}
        self._authentication_ids = set()
        self._unavailable = set()
        self._ready = False

    def preflight(self):
        users = self.scenario.users
        if (type(users) is not list or any(type(u) is not str or not u.strip() for u in users)
                or len(set(users)) != len(users)):
            raise SessionError.fixed("invalid declared users")
        for step in self.scenario.steps:
            if ((step.user is not None and type(step.user) is not str)
                    or (step.session is not None and (type(step.session) is not str or step.session != "new"))):
                raise SessionError.fixed("invalid step user or session policy")
            user = self.scenario.selected_user(step)
            if ((not users and (step.user is not None or step.session is not None))
                    or (users and user not in users)
                    or (len(users) > 1 and step.user is None)
                    or (user == "anonymous" and step.session is not None)):
                raise SessionError.fixed("invalid step user or session policy")
        named_users = [user for user in users if user != "anonymous"]
        if named_users and (not callable(call_external("Authenticator", getattr, self.auth, "identify", None))
                      or not callable(call_external("Authenticator", getattr, self.auth, "session", None))):
            raise SessionError.fixed("Authenticator with fixed user identity is required")
        principals = {}
        for user in named_users:
            try:
                principal = self.auth.identify(user)
            except Exception:
                raise SessionError.fixed("Authenticator could not identify a declared user") from None
            if type(principal) is not str or not principal.strip():
                raise SessionError.fixed("Authenticator returned an invalid principal identity")
            if principal in principals.values():
                raise SessionError.fixed("declared users must identify distinct accounts")
            principals[user] = principal
        self._principals = principals
        self._ready = True

    def current(self, user):
        return self._current.get(user)

    def acquire(self, user, *, new=False):
        if not self._ready:
            raise SessionError.fixed("authentication preflight has not completed")
        if user is None:
            if (self.scenario.users and "anonymous" not in self.scenario.users) or new:
                raise SessionError.fixed("anonymous authentication cannot replace a session")
            return SessionLease(None, 0, None)
        if user not in self._principals:
            raise SessionError.fixed("undeclared user")
        if user in self._unavailable and not new:
            raise SessionError.fixed("the user's authentication is unavailable; explicit session replacement is required")
        previous = self._current.get(user)
        if previous is not None and not new:
            return previous
        # Failed acquisition or replacement must not silently retry or fall back
        # to an earlier session when a later Scenario explicitly continues.
        self._unavailable.add(user)
        try:
            acquired = self.auth.session(user)
        except Exception:
            raise SessionError.fixed("Authenticator could not acquire the requested session") from None
        if not isinstance(acquired, UserSession):
            raise SessionError.fixed("Authenticator must return UserSession")
        if (type(acquired.principal_id) is not str
                or acquired.principal_id != self._principals[user]):
            raise SessionError.fixed("authentication changed the declared account")
        identity = acquired.authentication_id
        if type(identity) is not str or not identity.strip():
            raise SessionError.fixed("Authenticator returned an invalid authentication identity")
        if identity in self._authentication_ids:
            raise SessionError.fixed("Authenticator reused an authentication identity")
        self._authentication_ids.add(identity)
        lease = SessionLease(user, 1 if previous is None else previous.generation + 1,
                             acquired.credentials)
        self._current[user] = lease
        self._unavailable.remove(user)
        return lease
