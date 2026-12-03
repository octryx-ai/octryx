// A minimal SMTP client for the shared mailbox acceptance: one plain message to the harness's mail server (GreenMail),
// the way any sender's mail would arrive. No TLS, no auth: the test server takes local mail as it is.
import { createConnection } from "node:net";

export function sendMail({ host, port, from, to, subject, messageId }) {
  const lines = [`HELO octryx-e2e`, `MAIL FROM:<${from}>`, `RCPT TO:<${to}>`, "DATA",
    [`From: ${from}`, `To: ${to}`, `Subject: ${subject}`, `Message-ID: ${messageId}`, `Date: ${new Date().toUTCString()}`,
      "", "Sent by the shared mailbox acceptance.", "."].join("\r\n"), "QUIT"];
  return new Promise((resolve, reject) => {
    const socket = createConnection({ host, port });
    let buffer = "";
    socket.setEncoding("utf8");
    socket.on("data", (chunk) => {
      buffer += chunk;
      for (;;) {
        const end = buffer.indexOf("\r\n");
        if (end < 0) return;
        const reply = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        if (/^\d{3}-/.test(reply)) continue;
        if (!/^[23]\d\d /.test(reply)) {
          socket.destroy();
          reject(new Error(`the mail server answered: ${reply}`));
          return;
        }
        const next = lines.shift();
        if (next === undefined) {
          socket.end();
          resolve();
          return;
        }
        socket.write(`${next}\r\n`);
      }
    });
    socket.on("error", reject);
  });
}
