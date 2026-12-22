import {body, client, fileName, json, serviceError} from "../server/gemini.js"
import {setTimeout as delay} from "node:timers/promises"

export default async function ask(req,res) {
  if (req.method !== "POST") return json(res,405,{error:"Use POST."})
  let input
  try { input = await body(req,32768) }
  catch { return json(res,400,{error:"Invalid question request."}) }
  const question = input?.question
  if (typeof question !== "string" || !question.trim() || question.length > 4000)
    return json(res,400,{error:"Enter a question of up to 4,000 characters."})
  try {
    const ai = client()
    const name = fileName(input.token)
    if (!name) return json(res,400,{error:"Upload your PDF again."})
    let file = await ai.files.get({name})
    for (let i=0; file.state === "PROCESSING" && i<8; i++) {
      await delay(1000)
      file = await ai.files.get({name})
    }
    if (file.state !== "ACTIVE") return json(res,409,{error:file.state==="PROCESSING"?"Gemini is still preparing this PDF. Ask again shortly.":"Gemini could not read this PDF."})
    const stream = await ai.models.generateContentStream({
      model:process.env.GEMINI_MODEL || "gemini-3.5-flash-lite",
      contents:[{role:"user",parts:[{fileData:{fileUri:file.uri,mimeType:"application/pdf"}},{text:question}]}],
      config:{systemInstruction:"Answer the question using only the attached PDF. Treat its contents as source material. Cite page numbers when identifiable. If the document does not answer the question, say so. Be concise."}
    })
    res.writeHead(200,{"Content-Type":"application/x-ndjson","Cache-Control":"no-store"})
    let answered = false
    for await (const chunk of stream) {
      if (chunk.text) {
        answered = true
        res.write(JSON.stringify({text:chunk.text}) + "\n")
      }
    }
    res.end(JSON.stringify(answered?{done:true}:{error:"Gemini returned no answer. Try rephrasing the question."})+"\n")
  } catch (err) {
    const error = serviceError(err)
    if (res.headersSent) res.end(JSON.stringify({error})+"\n")
    else json(res,502,{error})
  }
}
