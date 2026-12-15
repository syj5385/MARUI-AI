// npm install openai
// NODE_EXTRA_CA_CERTS=../../Container/_shared/certs/caddy-root-ca.crt GATEWAY_KEY=... node examples/node_client.mjs
import OpenAI from "openai";

const url = "https://localhost:5447";
const apiKey = process.env.GATEWAY_KEY;
if (!apiKey) throw new Error("Set GATEWAY_KEY");
const headers = { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" };
const openai = new OpenAI({ baseURL: `${url}/v1`, apiKey, maxRetries: 0 });
console.log((await openai.models.list()).data.map((model) => model.id));

async function post(path, body) {
  const response = await fetch(url + path, {
    method: "POST", headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status} ${await response.text()}`);
  return response;
}

const session = await (await post("/v1/sessions", { name: "Example" })).json();
const path = "/v1/sessions/" + session.session_id;
const stream = await post(path + "/chat", { message: "안녕하세요", stream: true });
const decoder = new TextDecoder();
let buffer = "";
for await (const chunk of stream.body) {
  buffer += decoder.decode(chunk, { stream: true });
  let boundary;
  while ((boundary = buffer.indexOf("\n\n")) !== -1) {
    console.log(buffer.slice(0, boundary));
    buffer = buffer.slice(boundary + 2);
  }
}
await post(path + "/close");
