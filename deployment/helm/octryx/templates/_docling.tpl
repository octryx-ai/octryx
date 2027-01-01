{{- define "octryx.docling" -}}
{{- $secret := include "octryx.secretName" . -}}
- name: parser
  image: {{ include "octryx.image" .Values.images.parser }}
  command: ["/opt/app-root/bin/python", "-m", "uvicorn", "docling_serve.app:create_app", "--factory", "--uds", "/run/octryx-parser/docling.sock", "--no-proxy-headers"]
  securityContext: {{- include "octryx.containerSecurity" . | nindent 4 }}
    runAsUser: 1001
    runAsGroup: 0
  env:
    - {name: OMP_NUM_THREADS, value: "3"}
    - {name: DOCLING_SERVE_ENG_LOC_NUM_WORKERS, value: "1"}
    - name: DOCLING_SERVE_API_KEY
      valueFrom: {secretKeyRef: {name: {{ $secret }}, key: OCTRYX_KNOWLEDGE_PARSER_API_KEY}}
    - {name: DOCLING_SERVE_SINGLE_USE_RESULTS, value: "false"}
    - {name: DOCLING_SERVE_RESULT_REMOVAL_DELAY, value: "3600"}
    - {name: DOCLING_SERVE_ALLOWED_SOURCE_TYPES, value: '["file"]'}
    - {name: DOCLING_SERVE_ENABLE_REMOTE_SERVICES, value: "false"}
    - {name: DOCLING_SERVE_ALLOW_EXTERNAL_PLUGINS, value: "false"}
    - {name: DOCLING_SERVE_MAX_NUM_PAGES, value: "1500"}
    - {name: DOCLING_SERVE_MAX_FILE_SIZE, value: "33554432"}
    - {name: HF_HUB_OFFLINE, value: "1"}
  readinessProbe:
    exec:
      command: ["/opt/app-root/bin/python", "-c", "import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect('/run/octryx-parser/docling.sock'); s.close()"]
    periodSeconds: 10
    timeoutSeconds: 4
    initialDelaySeconds: 20
  resources: {{- toYaml .Values.resources.parser | nindent 4 }}
  volumeMounts:
    - {name: parser-socket, mountPath: /run/octryx-parser}
{{- end }}
