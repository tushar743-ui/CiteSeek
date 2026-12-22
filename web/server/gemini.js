import { GoogleGenAI } from "@google/genai"
import { createHmac, timingSafeEqual } from "node:crypto"

export function client() {
  if (!process.env.GEMINI_API_KEY) throw new Error("Missing GEMINI_API_KEY")
  return new GoogleGenAI({apiKey:process.env.GEMINI_API_KEY})
}

function signature(name) {
  return createHmac("sha256", process.env.GEMINI_API_KEY).update("CiteSeek PDF " + name).digest("base64url")
}

export function ticket(name) {
  return name + "." + signature(name)
}

export function fileName(token) {
  if (typeof token !== "string") return null
  const [name, mac, extra] = token.split(".")
  if (!/^files\/[a-z0-9-]{1,40}$/.test(name) || !mac || extra !== undefined) return null
  const expected = Buffer.from(signature(name))
  const actual = Buffer.from(mac)
  return actual.length === expected.length && timingSafeEqual(expected, actual) ? name : null
}

export async function body(req, limit) {
  if (req.body !== undefined) {
    if (typeof req.body === "object" && !Buffer.isBuffer(req.body)) return req.body
    return JSON.parse(req.body)
  }
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > limit) throw new Error("Request too large")
    chunks.push(chunk)
  }
  return JSON.parse(Buffer.concat(chunks))
}

export function json(res, code, data) {
  res.writeHead(code, {"Content-Type":"application/json","Cache-Control":"no-store"})
  res.end(JSON.stringify(data))
}

export function serviceError(err) {
  if (err.status === 429) return "Gemini quota reached. Try again later."
  if (err.status === 503) return "Gemini is busy. Try again shortly."
  if ([403,404].includes(err.status)) return "Gemini could not access the file or model. Upload the PDF again or check the server configuration."
  return "Gemini could not complete the request. Check the server configuration or try again."
}
