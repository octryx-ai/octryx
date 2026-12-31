CREATE OR REPLACE VIEW public.octryx_parse_demand AS
SELECT count(*) AS demand
FROM public.knowledge_projection_outbox AS job
WHERE job.operation = 'parse_revision'
  AND (
      job.state = 'claimed'
      OR (
          job.state = 'pending'
          AND (
              job.next_attempt_at <= timezone('UTC', CURRENT_TIMESTAMP)
              -- A retained task lives in this pod even while the worker waits to poll it.
              OR EXISTS (
                  SELECT 1 FROM public.knowledge_parse_tasks AS task
                  WHERE task.revision_id = job.revision_id
              )
          )
      )
  );

REVOKE ALL ON public.octryx_parse_demand FROM PUBLIC;
