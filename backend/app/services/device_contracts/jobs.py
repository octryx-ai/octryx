"""Device job state and event names for runners, routing and launchers."""

from ...models import DeviceJob

EVENT_TYPE = "device_job_event"
GATEWAY_JOB_KEY = "device_job_id"

STATUS_OFFERED = DeviceJob.STATUS_OFFERED
STATUS_RUNNING = DeviceJob.STATUS_RUNNING
STATUS_IDLE = "idle"
STATUS_REJECTED = "rejected"
STATUS_FAILED = "failed"
STATUS_LOST = DeviceJob.STATUS_LOST
STATUS_CLOSED = "closed"
# A chat turn no server runner was free for: no device yet, offered when a runner frees (``runner_queue``).
STATUS_WAITING = DeviceJob.STATUS_WAITING
ACTIVE_STATUSES = DeviceJob.ACTIVE_STATUSES
BUSY_STATUSES = DeviceJob.BUSY_STATUSES
OPEN_STATUSES = (STATUS_OFFERED, STATUS_RUNNING, STATUS_IDLE)
