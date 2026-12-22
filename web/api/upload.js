import {body, client, json, serviceError, ticket} from "../server/gemini.js"

export default async function upload(req, res) {
  if (req.method !== "POST") return json(res,405,{error:"Use POST."})
  let pdf
  try {
    const {data} = await body(req, 4200000)
    if (typeof data !== "string" || data.length > 4194304) throw Error()
    pdf = Buffer.from(data,"base64")
    if (pdf.subarray(0,5).toString() !== "%PDF-") throw Error()
  } catch {
    return json(res,400,{error:"Choose a valid PDF up to 3 MiB."})
  }
  try {
    const ai = client()
    const file = await ai.files.upload({file:new Blob([pdf],{type:"application/pdf"}),config:{mimeType:"application/pdf"}})
    if (file.state === "FAILED") throw Error()
    json(res,200,{token:ticket(file.name)})
  } catch (err) {
    json(res,502,{error:serviceError(err)})
  }
}
