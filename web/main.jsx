import React, {useRef, useState} from "react"
import {createRoot} from "react-dom/client"
import {ArrowUpRight, BookOpen, FileText, Search, Upload} from "lucide-react"
import {Button} from "./components/ui/button"
import "./style.css"

function encode(file) {
  return new Promise((resolve,reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result.split(",")[1])
    reader.onerror = () => reject(Error("Could not open this file."))
    reader.readAsDataURL(file)
  })
}
async function post(route, data) {
  const response = await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)})
  if (!response.ok) {
    const detail = await response.json().catch(()=>({}))
    throw Error(detail.error || "Request failed. Please try again.")
  }
  return response
}

function App() {
  const [pdf,setPdf] = useState(null)
  const [question,setQuestion] = useState("")
  const [answers,setAnswers] = useState([])
  const [status,setStatus] = useState("")
  const [error,setError] = useState("")
  const picker = useRef(null)
  async function upload(event) {
    const file = event.target.files[0]
    event.target.value = ""
    if (!file) return
    setError("")
    if (file.size > 3*1024*1024) return setError("Choose a PDF up to 3 MiB.")
    setStatus("Uploading to Gemini…")
    try {
      const reply = await post("upload",{data:await encode(file)})
      const {token} = await reply.json()
      setPdf({name:file.name,token})
      setQuestion("")
      setAnswers([])
    } catch (err) {setError(err.message)}
    finally {setStatus("")}
  }
  async function ask(event) {
    event.preventDefault()
    const q = question.trim()
    if (!pdf || !q || status) return
    setError("")
    setStatus("Reading your PDF…")
    try {
      const response = await post("ask",{token:pdf.token,question:q})
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
      let pending="", text="", done=false
      const id=crypto.randomUUID()
      setAnswers(prev=>[{id,question:q,text:""},...prev])
      while (true) {
        const part = await reader.read()
        if (part.done) break
        const lines = (pending+part.value).split("\n")
        pending = lines.pop()
        for (const line of lines) {
          const item=JSON.parse(line)
          if (item.error) throw Error(item.error)
          if (item.done) done=true
          if (item.text) {
            text+=item.text
            const updated=text
            setAnswers(prev=>prev.map(a=>a.id===id?{...a,text:updated}:a))
          }
        }
      }
      if (!done) throw Error("The answer was interrupted. Try again.")
      setQuestion("")
    } catch (err) {setError(err.message)}
    finally {setStatus("")}
  }
  return <><header><div className="brand"><BookOpen size={24}/> CiteSeek</div></header>
    <main className="reader"><section><h1>Ask your PDF<span>.</span></h1><p className="lead">Upload a document, then ask Gemini about its contents.</p>
    <div className="uploadPanel"><FileText size={24}/><div><strong>{pdf?.name || "Choose a PDF"}</strong><small>One PDF at a time · Up to 3 MiB · Sent to Gemini</small></div>
    <input hidden ref={picker} type="file" accept="application/pdf,.pdf" onChange={upload}/>
    <Button variant="outline" disabled={!!status} onClick={()=>picker.current.click()}><Upload/>{pdf?"Replace PDF":"Upload PDF"}</Button></div>
    <form onSubmit={ask}><label htmlFor="query">Search your PDF</label><div className="query"><Search size={18}/><input id="query" type="search" maxLength={4000} disabled={!pdf || !!status} value={question} onChange={e=>setQuestion(e.target.value)} placeholder={pdf?"Ask a question about this document":"Upload a PDF to ask a question"}/><Button disabled={!pdf || !question.trim() || !!status}>Ask <ArrowUpRight/></Button></div></form>
    <p role="status" className="notice">{status}</p>{error && <p role="alert" className="error">{error}</p>}
    {answers.length>0 && <div className="sectionTitle"><h2>Answers</h2></div>}
    {answers.map(a=><article key={a.id}><h3>{a.question}</h3><p className="response">{a.text}</p></article>)}</section></main></>
}
createRoot(document.getElementById("root")).render(<App/>)
