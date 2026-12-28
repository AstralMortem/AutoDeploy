from asyncio import Lock
from collections import defaultdict

from autodeploy.projects.core.domain.ids import ApplicationID

# Held while a job of the application starts, and while its data is replaced: then none may start.
# In memory is enough: only one worker runs at a time.
job_starts: defaultdict[ApplicationID, Lock] = defaultdict(Lock)
