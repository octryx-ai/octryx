// Every provider brand. A build with OCTRYX_PROVIDERS replaces this list (scripts/providerPacks.ts).
import type { ProviderBrand } from "./types";
import aws from "./aws/brand";
import azure from "./azure/brand";
import bitbucket from "./bitbucket/brand";
import confluence from "./confluence/brand";
import datadog from "./datadog/brand";
import elasticsearch from "./elasticsearch/brand";
import gcp from "./gcp/brand";
import github from "./github/brand";
import gitlab from "./gitlab/brand";
import grafana from "./grafana/brand";
import jenkins from "./jenkins/brand";
import jira from "./jira/brand";
import kubernetes from "./kubernetes/brand";
import loki from "./loki/brand";
import notion from "./notion/brand";
import pagerduty from "./pagerduty/brand";
import postgres from "./postgres/brand";
import prometheus from "./prometheus/brand";
import sentry from "./sentry/brand";
import servicenow from "./servicenow/brand";
import sharepoint from "./sharepoint/brand";

export const providerBrands: ProviderBrand[] = [
  aws, azure, bitbucket, confluence, datadog, elasticsearch, gcp, github, gitlab, grafana, jenkins, jira, kubernetes,
  loki, notion, pagerduty, postgres, prometheus, sentry, servicenow, sharepoint,
];
