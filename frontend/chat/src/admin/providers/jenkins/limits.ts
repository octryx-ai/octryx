import type { ProviderLimits } from "../limitTypes";
import { objectList } from "../limitTypes";

const limits: ProviderLimits = { key: "jenkins", label: "Jenkins", fields: { jenkins_allowed_jobs: objectList("job_name") } };

export default limits;
