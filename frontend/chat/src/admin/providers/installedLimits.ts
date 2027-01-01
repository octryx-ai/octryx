import type { ProviderLimits } from "./limitTypes";
import aws from "./aws/limits";
import bitbucket from "./bitbucket/limits";
import confluence from "./confluence/limits";
import gcp from "./gcp/limits";
import github from "./github/limits";
import gitlab from "./gitlab/limits";
import jenkins from "./jenkins/limits";
import jira from "./jira/limits";
import kubernetes from "./kubernetes/limits";
import servicenow from "./servicenow/limits";

export const providerLimits: ProviderLimits[] = [aws, bitbucket, confluence, gcp, github, gitlab, jenkins, jira, kubernetes, servicenow];
