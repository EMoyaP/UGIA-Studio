"""Bounded local planning for the Studio agent. Large task plans are split into resumable-sized JSON phases."""
from __future__ import annotations
import json, re, time, urllib.error

GENERIC_SYSTEM = """Eres planificador previo de un agente de programación local. No ejecutas acciones ni afirmas haber inspeccionado archivos. La petición original manda; el plan no concede permisos. Devuelve SOLO JSON: {\"summary\": string breve, \"steps\": [2-5 pasos], \"checks\": [1-4 comprobaciones observables], \"assumptions\": [0-3 cosas que el agente debe verificar], \"blocking_question\": string}. No inventes rutas o capacidades. No preguntes por preferencias menores: el agente inspeccionará el workspace. Conserva el alcance y las aprobaciones existentes."""
Z_BIBLE = """Eres guionista senior de videojuegos. Con la solicitud original como autoridad, construye la biblia narrativa de Zoccer, no el guion de los niveles. Devuelve SOLO JSON con summary y script. Incluye premisa, tono, protagonista personalizable y su familia, motivaciones/relaciones, detonante del brote, reglas dramáticas, arco del protagonista, tema emocional y desenlace familiar. En español, claro y útil para producción, 350-500 palabras. Respeta las restricciones del usuario. No inventes capacidades técnicas."""
Z_LEVEL = """Eres guionista y diseñador de niveles senior. Desarrolla SOLO el nivel indicado de Zoccer, como bloque de guion de producción compacto, y su ficha de storyboard. Devuelve SOLO JSON {\"script\": string, \"storyboard\": object}. El texto script debe tener 180-260 palabras e incluir escena de apertura, acciones jugables, dos o tres líneas de diálogo naturales, cambio emocional y cierre causal. La ficha storyboard debe incluir id, lugar/momento, objetivo_jugable, apertura, recorrido, set_piece, enemigos_y_obstaculos, beat_narrativo, cierre y transicion. Respeta el orden, la misión específica, el arco de familia y continuidad. No repitas la misma misión en varios niveles. No añadas un prólogo ni niveles extra."""
Z_BOARD_REPAIR = """Eres editor de continuidad y datos de producción. Corrige SOLO el formato de la ficha storyboard entregada. Conserva su contenido válido y completa cualquier campo ausente a partir del guion y del objetivo del nivel, sin inventar personajes ni cambiar la historia. Devuelve SOLO JSON {\"storyboard\":{\"id\":string,\"lugar/momento\":string,\"objetivo_jugable\":string,\"apertura\":string,\"recorrido\":string,\"set_piece\":string,\"enemigos_y_obstaculos\":string,\"beat_narrativo\":string,\"cierre\":string,\"transicion\":string}}. Los diez valores deben ser texto breve no vacío; no uses arrays ni objetos como valores."""
Z_STORIES = """Eres product owner y arquitecto de software de videojuegos. Devuelve SOLO JSON {\"stories\":[...]} con exactamente cinco historias pequeñas y ordenadas por dependencia. Cada una: id US-01..US-05, title, user_story (Como..., quiero..., para...), acceptance_criteria (2 criterios breves y verificables), file (UN archivo relativo confirmado en el contexto o un archivo nuevo razonable; nunca absoluto ni ..), dependencies (ids), verification (una comprobación concreta). Una story por conversación, unidades pequeñas. No marques ninguna como hecha. No asignes el mismo archivo a dos stories."""
Z_INTEGRATION = """Devuelve SOLO JSON con integration (2-3 pasos cortos, máximo 180 caracteres por paso, para futura integración/compilación/validación) y checks (2-3 verificaciones observables de máximo 180 caracteres cada una). No afirmes que se ejecutaron."""
Z_FILE_REPAIR = """Corrige únicamente los campos file de las cinco historias. Conserva IDs US-01..US-05 y asigna cinco rutas relativas distintas y seguras, bajo src/ o game/, adecuadas al alcance; no uses rutas absolutas, .., archivos de configuración/sistema ni el mismo archivo dos veces. Devuelve SOLO JSON {\"files\":[{\"id\":\"US-01\",\"file\":\"src/...\"},...]}. Cada ruta debe ser un archivo de código que esa historia pueda crear o modificar de forma aislada."""


def _call(prompt, local_api, port, model, lock, budget, phase):
    # Planning is sequential but shares the same local inference lock with chat
    # and agent turns. Wait for a bounded interval instead of failing instantly
    # between phases when another local request briefly owns the model.
    if not lock.acquire(timeout=300):
        raise ValueError(f"Qwen4 siguió ocupado más de 300 s antes de la fase «{phase}». No se modificaron archivos.")
    started=time.monotonic()
    try:
        active_budget=budget
        while True:
            try:
                result=local_api("/v1/chat/completions",{"model":model,"messages":[{"role":"user","content":prompt}],"stream":False,"temperature":0.15,"max_tokens":active_budget,"reasoning_effort":"none","response_format":{"type":"json_object"}},port=port,timeout=300,max_bytes=131072)
                break
            except urllib.error.HTTPError as exc:
                try: detail=exc.read(2048).decode("utf-8","replace")
                except OSError: detail=str(exc)
                truncated=("structured_output_failed" in detail and "increase the output budget" in detail)
                if truncated and active_budget<4096:
                    active_budget=min(max(active_budget*2,1024),4096)
                    continue
                raise RuntimeError(f"Qwen4 falló en la fase «{phase}» (HTTP {exc.code}, límite {active_budget} tokens): {detail[:700]}") from exc
            except (urllib.error.URLError,TimeoutError) as exc:
                raise RuntimeError(f"No se pudo completar la inferencia local en la fase «{phase}»: {exc}") from exc
    finally:
        lock.release()
    elapsed=round(time.monotonic()-started,2)
    choices=result.get("choices") if isinstance(result,dict) else None
    choice=choices[0] if isinstance(choices,list) and choices and isinstance(choices[0],dict) else {}
    message=choice.get("message",{})
    content=message.get("content") if isinstance(message,dict) else None
    if isinstance(content,list): content="".join(x.get("text","") for x in content if isinstance(x,dict))
    if not isinstance(content,str): raise RuntimeError(f"Qwen4 no devolvió contenido en la fase «{phase}».")
    if choice.get("finish_reason")=="length": raise RuntimeError(f"Qwen4 agotó el límite de {active_budget} tokens en «{phase}»; no se guardó ni envió código. Esta fase se debe acortar.")
    try: data=json.loads(content)
    except ValueError as exc: raise RuntimeError(f"Qwen4 devolvió JSON incompleto o inválido en «{phase}»; no se envió nada al agente.") from exc
    if not isinstance(data,dict): raise RuntimeError(f"La fase «{phase}» no devolvió un objeto JSON.")
    usage=result.get("usage",{}) if isinstance(result,dict) else {}; timings=result.get("timings",{}) if isinstance(result,dict) else {}
    usage=usage if isinstance(usage,dict) else {}; timings=timings if isinstance(timings,dict) else {}
    return data,{"phase":phase,"elapsed_seconds":elapsed,"prompt_tokens":usage.get("prompt_tokens"),"completion_tokens":usage.get("completion_tokens"),"tokens_per_second":timings.get("predicted_per_second"),"output_budget":active_budget}


def _list(data,key,lo,hi):
    value=data.get(key)
    if not isinstance(value,list) or not lo<=len(value)<=hi: raise RuntimeError(f"El plan local contiene una lista {key} fuera del formato previsto.")
    return value

def _texts(data,key,lo,hi,max_chars=500):
    values=_list(data,key,lo,hi)
    if any(not isinstance(x,str) or not x.strip() or len(x)>max_chars for x in values): raise RuntimeError(f"El plan local contiene elementos inválidos en {key}.")
    return [x.strip() for x in values]

def _clean_json(value): return json.dumps(value,ensure_ascii=False,separators=(",",":"))

def analyze(objective,local_api,port,model,lock,workspace_context=""):
    if not isinstance(objective,str) or not objective.strip() or len(objective)>3000: raise ValueError("La petición del agente no es válida para el análisis previo.")
    if not isinstance(model,str) or not model: raise ValueError("No hay un modelo local seleccionado para analizar la petición.")
    zoccer=bool(re.search(r"\bzoccer\b|\bhistorias? de usuario\b|\bstoryboard\b",objective,re.I))
    context=workspace_context[:7000]
    if not zoccer:
        data,metric=_call(GENERIC_SYSTEM+"\n\nPETICIÓN:\n"+objective.strip()+"\n\nCONTEXTO ACOTADO DEL WORKSPACE:\n"+context,local_api,port,model,lock,720,"plan genérico")
        plan={"mode":"generic","summary":data.get("summary"),"steps":_texts(data,"steps",2,5),"checks":_texts(data,"checks",1,4),"assumptions":_texts(data,"assumptions",0,3),"blocking_question":data.get("blocking_question","")}
        metrics=[metric]
    else:
        base="PETICIÓN ORIGINAL (autoridad):\n"+objective.strip()+"\n\nCONTEXTO ACOTADO DEL WORKSPACE, puede ser parcial:\n"+context
        bible,bm=_call(Z_BIBLE+"\n\n"+base,local_api,port,model,lock,1000,"biblia narrativa")
        if not isinstance(bible.get("summary"),str) or not bible["summary"].strip() or not isinstance(bible.get("script"),str) or len(bible["script"])<700: raise RuntimeError("La biblia narrativa de Zoccer quedó incompleta; no se escribió el backlog.")
        levels=[]; metrics=[bm]
        for index in range(1,5):
            prior=levels[-1]["script"][-900:] if levels else "Inicio del juego. Aún no se ha llegado al primer giro."
            prompt=(Z_LEVEL+f"\n\nNIVEL: {index} de 4.\n\n"+base+"\n\nBIBLIA NARRATIVA:\n"+bible["script"]+"\n\nCONTINUIDAD INMEDIATA ANTERIOR:\n"+prior)
            data,metric=_call(prompt,local_api,port,model,lock,700,f"guion y storyboard del nivel {index}")
            if not isinstance(data.get("script"),str) or len(data["script"])<700: raise RuntimeError(f"El guion del nivel {index} quedó demasiado corto; no se escribió el backlog.")
            board=data.get("storyboard")
            required=("id","lugar/momento","objetivo_jugable","apertura","recorrido","set_piece","enemigos_y_obstaculos","beat_narrativo","cierre","transicion")
            if isinstance(board,dict):
                board={k:(v.strip() if isinstance(v,str) else _clean_json(v) if isinstance(v,(dict,list)) else "") for k,v in board.items()}
            if not isinstance(board,dict) or any(not isinstance(board.get(k),str) or not board[k].strip() for k in required):
                repair_prompt=(Z_BOARD_REPAIR+f"\n\nNIVEL {index} de 4. OBJETIVO ORIGINAL:\n{objective.strip()}\n\nGUION GENERADO:\n{data['script']}\n\nFICHA RECIBIDA:\n{_clean_json(data.get('storyboard'))}")
                repaired,repair_metric=_call(repair_prompt,local_api,port,model,lock,800,f"reparación storyboard nivel {index}")
                metrics.append(repair_metric)
                board=repaired.get("storyboard")
                if isinstance(board,dict): board={k:(v.strip() if isinstance(v,str) else _clean_json(v) if isinstance(v,(dict,list)) else "") for k,v in board.items()}
                if not isinstance(board,dict) or any(not isinstance(board.get(k),str) or not board[k].strip() for k in required):
                    missing=[k for k in required if not isinstance(board,dict) or not isinstance(board.get(k),str) or not board[k].strip()]
                    raise RuntimeError(f"La ficha del storyboard del nivel {index} sigue incompleta tras corregirla; faltan: {', '.join(missing)}.")
            levels.append({"script":data["script"],"storyboard":board}); metrics.append(metric)
        narrative="\n\n".join(["BIBLIA NARRATIVA\n"+bible["script"]]+[f"NIVEL {i}: {item['storyboard']['lugar/momento']}\n{item['script']}" for i,item in enumerate(levels,1)])
        board=[item["storyboard"] for item in levels]
        stories,sm=_call(Z_STORIES+"\n\nPETICIÓN:\n"+objective.strip()+"\n\nARCHIVOS RELEVANTES:\n"+context+"\n\nGUION Y ESTRUCTURA DE NIVELES:\n"+_clean_json({"summary":bible["summary"],"storyboard":board}),local_api,port,model,lock,1400,"backlog Agile")
        integration,im=_call(Z_INTEGRATION+"\n\nPETICIÓN:\n"+objective.strip()+"\n\nSTORIES:\n"+_clean_json(stories),local_api,port,model,lock,400,"plan de integración")
        metrics.extend([sm,im])
        if len(narrative)<3500: raise RuntimeError("El guion de producción ensamblado quedó demasiado breve; no se escribió el backlog ni se envió al agente.")
        items=_list(stories,"stories",5,5)
        if any(not isinstance(item,dict) or item.get("id")!=f"US-{i:02d}" for i,item in enumerate(items,1)):
            raise RuntimeError("El backlog no tiene ids consecutivos US-01..US-05.")
        files=[item.get("file","") for item in items]
        if len({f.casefold() for f in files if isinstance(f,str)})!=len(items):
            repair,rm=_call(Z_FILE_REPAIR+"\n\nHISTORIAS:\n"+_clean_json(items)+"\n\nCONTEXTO REAL DEL WORKSPACE:\n"+context,local_api,port,model,lock,500,"reparación de rutas del backlog")
            metrics.append(rm)
            corrected=repair.get("files")
            if not isinstance(corrected,list): raise RuntimeError("Qwen4 no pudo corregir las rutas repetidas del backlog; el agente no se inició.")
            mapping={x.get("id"):x.get("file") for x in corrected if isinstance(x,dict)}
            for item in items:
                if isinstance(mapping.get(item["id"]),str): item["file"]=mapping[item["id"]]
        used_files=set()
        for i,item in enumerate(items,1):
            file=item.get("file","")
            normalized=file.replace("\\","/") if isinstance(file,str) else ""
            if not normalized.strip() or normalized.startswith("/") or re.match(r"^[A-Za-z]:",normalized) or ".." in normalized.split("/") or ":" in normalized:
                raise RuntimeError(f"Ruta relativa insegura o vacía en {item.get('id')}.")
            if normalized.casefold() in used_files: raise RuntimeError("Qwen4 repitió una ruta tras la reparación; el agente no se inició.")
            used_files.add(normalized.casefold())
            if not isinstance(item.get("acceptance_criteria"),list) or not 2<=len(item["acceptance_criteria"])<=3 or any(not isinstance(c,str) or not c.strip() for c in item["acceptance_criteria"]): raise RuntimeError(f"Criterios de aceptación inválidos en {item['id']}.")
            item["file"]=normalized
            item["status"]="pending"; item["implementation_result"]=None; item["verification_result"]=None; item["conversation_id"]=None
        try:
            integration_steps=_texts(integration,"integration",2,3,2000)
        except RuntimeError:
            # This is a future validation checklist, not claimed execution.
            # Keep a nearly complete narrative/backlog instead of discarding it
            # because Qwen returned malformed auxiliary integration prose.
            integration_steps=["Integrar las historias terminadas respetando sus dependencias y revisar los cambios combinados.","Ejecutar la compilación local y corregir únicamente fallos reproducibles del proyecto integrado."]
        try:
            checks=_texts(integration,"checks",2,3,2000)
        except RuntimeError:
            checks=["Comprobar el arranque, controles y progresión de los cuatro niveles en ejecución local.","Verificar idiomas, dificultades, menú, pausa, reinicio y créditos con pruebas observables."]
        plan={"mode":"zoccer","summary":bible["summary"],"script":narrative,"storyboard":board,"stories":items,"integration":integration_steps,"checks":checks,"blocking_question":""}
    plan["metrics"]={"elapsed_seconds":round(sum(m["elapsed_seconds"] for m in metrics),2),"prompt_tokens":sum(m.get("prompt_tokens") or 0 for m in metrics),"completion_tokens":sum(m.get("completion_tokens") or 0 for m in metrics),"tokens_per_second":None,"model":model,"local":True,"phases":metrics}
    return plan

def format_plan(plan):
    m=plan["metrics"]
    lines=["**Plan local de Qwen4**","",plan["summary"]]
    if plan["mode"]=="zoccer":
        lines += ["", "Guion, storyboard y backlog guardados localmente. El agente empieza solo US-01; cada historia pasa por programar, revisar cambios y verificar criterios antes de marcarse como hecha.","", "**Historias**"]
        lines += [f"- {s['id']}: {s['title']} · pendiente" for s in plan["stories"]]
    else:
        lines += ["", "**Plan para el agente**"]+[f"{i}. {s}" for i,s in enumerate(plan["steps"],1)]
        lines += ["", "**Verificaciones**"]+[f"- {s}" for s in plan["checks"]]
    lines += ["",f"Qwen4 local · {m['elapsed_seconds']:.1f} s · {m['completion_tokens']} tokens de planificación"]
    return "\n".join(lines)

def compose_objective(objective,plan):
    if plan["mode"]=="zoccer":
        story=plan["stories"][0]
        detail={k:story[k] for k in ("id","title","user_story","acceptance_criteria","file","dependencies","verification")}
        return ("PETICIÓN ORIGINAL (autoridad):\n"+objective.strip()+"\n\nTRABAJA SOLO ESTA HISTORIA AGILE; no empieces la siguiente.\n"+json.dumps(detail,ensure_ascii=False,indent=2)+"\n\nCiclo obligatorio: lee la story y sus dependencias; modifica solo el archivo asignado; informa el cambio como implemented_review_pending; luego revisa el diff contra cada criterio, ejecuta una comprobación real y corrige regresiones dentro del alcance. Solo si la comprobación termina con código 0 y todos los criterios quedan satisfechos, termina con la línea exacta STORY_RESULT: DONE y evidencia concreta. Si no, termina STORY_RESULT: REVIEW_PENDING o STORY_RESULT: BLOCKED explicando por qué. No cambies el backlog ni marques otras stories. Conserva las aprobaciones humanas y límites del workspace.")
    return ("Petición original del usuario (autoridad):\n"+objective.strip()+"\n\nPlan preparatorio local (orientativo):\n"+json.dumps({k:v for k,v in plan.items() if k!="metrics"},ensure_ascii=False)+"\n\nInspecciona primero el workspace, comprueba los supuestos, sigue las aprobaciones existentes y verifica el resultado con evidencia. No afirmes que un paso se completó sin ejecutarlo.")
