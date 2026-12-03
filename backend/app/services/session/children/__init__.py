"""Child sessions: a session starts sessions of its own on the server runner pool (``spawn``), each holding one of the
parent's slots while it runs (``slots``) and giving it back when its turn ends (``ended``)."""
