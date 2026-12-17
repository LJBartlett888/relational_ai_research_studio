"""Local Relational AI Research Studio. Run with: python -m streamlit run app.py --server.address 127.0.0.1"""
import hashlib
import io
import json
import re
import sqlite3
import time
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from engine import LABELS, classify, extract_codebook, parse
import storage as db

db.initialize()
st.set_page_config(page_title='Relational AI Research Studio',page_icon='🔬',layout='wide')
st.title('Relational AI Research Studio')
st.caption('Local, persistent screening workspace · Ollama is free to run locally · OpenAI API is optional and billed separately')


def fetch(sql,params=()):return db.rows(sql,params)
def digest(blob):return hashlib.sha256(blob).hexdigest()
def options(items):return {f"#{x['id']} · {x['name']}":x['id'] for x in items}
def excel_bytes(df):
    out=io.BytesIO()
    with pd.ExcelWriter(out,engine='openpyxl') as writer:
        df.to_excel(writer,index=False,sheet_name='Results')
    return out.getvalue()
def label_values():return ['INCLUDE','EXCLUDE','REVIEW']
def normalize(label):return (label or '').strip().upper()

def all_runs():
    return fetch('''SELECT r.*,d.name dataset,c.name codebook, (SELECT COUNT(*) FROM predictions p WHERE p.run_id=r.id) completed
    FROM runs r JOIN datasets d ON r.dataset_id=d.id JOIN codebooks c ON c.id=r.codebook_id ORDER BY r.id DESC''')

def results_for(run_id):
    return pd.DataFrame(fetch('''SELECT p.id prediction_id,p.run_id,s.post_id,s.row_number,s.content,s.human_label,
    p.classification,p.explanation,p.evidence,p.error,p.elapsed,p.input_tokens,p.output_tokens,p.created,
    s.id internal_post_id FROM predictions p JOIN posts s ON s.id=p.post_id WHERE p.run_id=? ORDER BY s.row_number''',(run_id,)))

def reviews_for(run_id):
    return fetch('''SELECT v.*,s.post_id FROM reviews v JOIN posts s ON s.id=v.post_id WHERE run_id=? ORDER BY v.id DESC''',(run_id,))

with st.sidebar:
    st.header('Workspace')
    page=st.radio('Navigate', ['Overview','Datasets & Codebooks','Run classifier','Run history','Human-AI review','Compare & evaluate','Research journal','Export & backup'],label_visibility='collapsed')
    st.divider()
    researcher=st.text_input('Researcher display name',value='Researcher',help='For attribution only; not an authentication mechanism.')
    st.caption(f'Data folder: `{db.HOME}`')
    st.caption('Local-only by default. Do not open the Streamlit port to the internet.')

datasets=fetch('SELECT * FROM datasets ORDER BY id DESC')
codebooks=fetch('SELECT id,name,hash,created,notes FROM codebooks ORDER BY id DESC')
runs=all_runs()

if page=='Overview':
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Datasets',len(datasets));c2.metric('Codebooks',len(codebooks));c3.metric('Runs',len(runs))
    c4.metric('Predictions',fetch('SELECT COUNT(*) n FROM predictions')[0]['n'])
    st.info('Start with Datasets & Codebooks, then Run classifier. All completed posts are saved in SQLite. Exports/backups are available anytime.')
    if runs:
        st.subheader('Recent runs')
        st.dataframe(pd.DataFrame(runs)[['id','name','created','provider','model','status','completed','sample_size']],hide_index=True,use_container_width=True)
    st.markdown('**Methodology note:** Model judgments are research screening suggestions. Use adjudicated human labels and a held-out evaluation set before claiming validity.')

elif page=='Datasets & Codebooks':
    left,right=st.columns(2)
    with left:
        st.subheader('Import dataset')
        upl=st.file_uploader('Excel or CSV',type=['xlsx','csv'],key='dataset')
        if upl is not None:
            try:
                raw=upl.getvalue()
                df=pd.read_excel(io.BytesIO(raw),engine='openpyxl') if upl.name.lower().endswith('.xlsx') else pd.read_csv(io.BytesIO(raw))
                if df.empty:st.error('Dataset is empty.')
                else:
                    cols=list(df.columns)
                    st.dataframe(df.head(5),use_container_width=True)
                    text_col=st.selectbox('Post body/text column',cols,index=next((i for i,c in enumerate(cols) if any(k in str(c).lower() for k in ('body','content','text'))),0))
                    title_col=st.selectbox('Optional title column (prepend to body)',['(none)']+cols)
                    id_col=st.selectbox('Post ID column',['(row number)']+cols)
                    human_col=st.selectbox('Existing human labels',['(none)']+cols)
                    if st.button('Import dataset',type='primary'):
                        working=df.copy()
                        if title_col!='(none)' and title_col!=text_col:
                            working['_combined_post_text']=working[title_col].fillna('').astype(str)+'\n\n'+working[text_col].fillna('').astype(str)
                            text_col='_combined_post_text'
                        fingerprint=digest(raw+str((text_col,title_col,id_col,human_col)).encode())
                        dataset_id,added=db.add_dataset(working,upl.name,fingerprint,None if id_col=='(row number)' else id_col,text_col,None if human_col=='(none)' else human_col)
                        st.success(f"Dataset #{dataset_id} {'imported' if added else 'already exists'}; {len(working)} rows.")
            except Exception as exc:st.error(f'Could not import dataset: {exc}')
        st.subheader('Available datasets')
        if datasets:st.dataframe(pd.DataFrame(datasets)[['id','name','row_count','imported']],hide_index=True,use_container_width=True)
    with right:
        st.subheader('Save codebook version')
        file=st.file_uploader('TXT, DOCX, or text PDF',type=['txt','docx','pdf'],key='codebook')
        extracted=''
        if file:
            try:extracted=extract_codebook(file)
            except Exception as exc:st.error(str(exc))
        book_text=st.text_area('Instructions (editable)',value=extracted,height=220,help='Review extracted text; edits here will be saved as the exact version used in runs.')
        book_name=st.text_input('Codebook version name',value=file.name if file else 'Codebook v1')
        book_note=st.text_input('Change summary / notes')
        if st.button('Save immutable codebook version'):
            if not book_text.strip():st.error('Codebook cannot be empty.')
            else:
                cbid,added=db.add_codebook(book_name,book_text,digest(book_text.encode()),book_note)
                st.success(f"Codebook #{cbid} {'saved' if added else 'already exists'}.")
        if codebooks:
            st.subheader('Saved versions')
            st.dataframe(pd.DataFrame(codebooks)[['id','name','created','notes']],hide_index=True,use_container_width=True)
            chosen=st.selectbox('Inspect version',list(options(codebooks)))
            if chosen:
                content=fetch('SELECT content FROM codebooks WHERE id=?',(options(codebooks)[chosen],))[0]['content']
                st.text_area('Version text (read-only)',value=content,height=175,disabled=True)

elif page=='Run classifier':
    if not datasets or not codebooks:st.warning('Import a dataset and save a codebook version first.');st.stop()
    dmap=options(datasets);cmap=options(codebooks)
    col1,col2=st.columns(2)
    with col1:
        chosen_dataset=st.selectbox('Dataset',list(dmap))
        selected_ds=dmap[chosen_dataset]
        chosen_cb=st.selectbox('Codebook version',list(cmap))
        selected_cb=cmap[chosen_cb]
        total=fetch('SELECT COUNT(*) n FROM posts WHERE dataset_id=?',(selected_ds,))[0]['n']
        count=st.number_input('Number of posts (first N rows)',min_value=1,max_value=total,value=min(5,total))
        run_name=st.text_input('Run name',value='Pilot run')
        run_notes=st.text_area('Run hypothesis / notes',height=90)
    with col2:
        provider=st.radio('Provider',['Ollama','OpenAI API'],horizontal=True)
        api_key=''
        if provider=='Ollama':
            st.caption('No API charges; model must be installed in Ollama.')
            installed=[]
            try:
                from ollama import Client
                listed=Client(host='http://127.0.0.1:11434',timeout=4).list()
                installed=[str(getattr(m,'model','')) for m in listed.models]
            except Exception:st.warning('Ollama is not reachable. Open Ollama and download a model using `ollama pull qwen3:0.6b`.')
            model=st.selectbox('Local model',installed if installed else ['qwen3:0.6b','qwen3:1.7b'])
            acknowledged=True
        else:
            st.warning('Paid API requests. A ChatGPT subscription does not include API credits.')
            api_key=st.text_input('API key (never persisted)',type='password')
            model=st.text_input('Model ID',value='gpt-4.1-mini')
            acknowledged=st.checkbox('I have authorization to send this dataset and accept API charges')
        st.caption('No real financial spending cap is enforced. Run a small pilot first.')
        st.caption('Only the codebook and post text are sent to the selected provider. Local mode makes no cloud inference calls.')
    ready=(bool(model) and acknowledged and (provider=='Ollama' or bool(api_key)))
    if st.button('Create and run new batch',type='primary',disabled=not ready):
        run_id=db.add_run(selected_ds,selected_cb,provider,model,{'temperature':0},int(count),run_name,researcher,run_notes)
        st.session_state['active_run']=run_id
        st.success(f'Run #{run_id} created. Starting classification.')
    incomplete=[r for r in runs if r['status'] in ('pending','interrupted')]
    if incomplete:
        names={f"#{r['id']} {r['name']} ({r['completed']}/{r['sample_size']})":r['id'] for r in incomplete}
        target=st.selectbox('Resume saved run',list(names))
        if st.button('Resume selected run'):
            resume_id=names[target]
            saved=next(r for r in incomplete if r['id']==resume_id)
            if saved['provider']!=provider or saved['model']!=model:st.error('Switch provider/model to exactly match the saved run before resuming.')
            elif not ready:st.error('Configure provider credentials and permissions before resuming.')
            else:st.session_state['active_run']=resume_id
    if st.session_state.get('active_run'):
        rid=st.session_state.pop('active_run')
        current=fetch('SELECT * FROM runs WHERE id=?',(rid,))[0]
        cb=fetch('SELECT content FROM codebooks WHERE id=?',(current['codebook_id'],))[0]['content']
        todo=fetch('''SELECT s.id,s.content,s.row_number FROM posts s WHERE s.dataset_id=? AND s.row_number<=? AND NOT EXISTS
           (SELECT 1 FROM predictions p WHERE p.run_id=? AND p.post_id=s.id) ORDER BY s.row_number''',
           (current['dataset_id'],current['sample_size'],rid))
        progress=st.progress(0)
        db.set_run_status(rid,'interrupted')
        for n,item in enumerate(todo,1):
            start=time.monotonic();raw='';label='ERROR';exp='';evidence='';err='';tin=tout=None
            try:
                if not (item['content'] or '').strip():raise ValueError('Blank post')
                raw,tin,tout=classify(provider,model,api_key,cb,item['content'])
                label,exp,evidence,err=parse(raw,item['content'])
            except Exception as exc:
                # Avoid exporting raw exception data which might contain credentials.
                err=type(exc).__name__ + ': inference failed; see local terminal for diagnostics.'
            db.add_prediction(rid,item['id'],label,exp,evidence,raw,tin,tout,round(time.monotonic()-start,2),err)
            progress.progress(n/len(todo))
        db.set_run_status(rid,'complete')
        st.success(f'Run #{rid} finished. Completed {len(todo)} new posts; results permanently saved.')
        st.caption('If a process stops unexpectedly, the next launch offers Resume. Already saved predictions are not recomputed.')

elif page=='Run history':
    if not runs:st.info('No runs yet.');st.stop()
    names={f"#{r['id']} · {r['name']} · {r['created'][:16]}":r['id'] for r in runs}
    sel=st.selectbox('Choose historical run',list(names));rid=names[sel]
    r=next(r for r in runs if r['id']==rid)
    st.write(f"**Provider:** {r['provider']} · **Model:** {r['model']} · **Codebook:** {r['codebook']} · **Posts:** {r['completed']}/{r['sample_size']} · **Status:** {r['status']}")
    st.caption(f"Researcher: {r['researcher'] or 'unknown'} | Dataset: {r['dataset']} | Notes: {r['notes'] or 'None'}")
    frame=results_for(rid)
    if len(frame):
        st.dataframe(frame[['post_id','human_label','classification','explanation','evidence','error','elapsed']],hide_index=True,use_container_width=True)
        st.download_button('Download run results (Excel)',excel_bytes(frame),file_name=f'run_{rid}_results.xlsx')
        if (frame['error'].fillna('')!='').any():st.warning('Some predictions failed. Review ERROR rows before analysis.')
    else:st.info('No completed predictions.')

elif page=='Human-AI review':
    if not runs:st.info('Run the classifier first.');st.stop()
    names={f"#{r['id']} · {r['name']}":r['id'] for r in runs}
    rid=names[st.selectbox('Run to review',list(names))]
    df=results_for(rid)
    if df.empty:st.info('No predictions yet.');st.stop()
    df['human_norm']=df['human_label'].fillna('').map(normalize)
    filt=st.selectbox('Filter',['All','Disagreements','AI REVIEW or ERROR','Human INCLUDE / AI EXCLUDE'])
    if filt=='Disagreements':df=df[df.human_norm.isin(LABELS)&(df.human_norm!=df.classification)]
    elif filt=='AI REVIEW or ERROR':df=df[df.classification.isin(['REVIEW','ERROR'])]
    elif filt=='Human INCLUDE / AI EXCLUDE':df=df[(df.human_norm=='INCLUDE')&(df.classification=='EXCLUDE')]
    if df.empty:st.info('No posts match this filter.');st.stop()
    record_ids=[int(x) for x in df.internal_post_id]
    labelmap={f"{i+1}. {str(df.iloc[i].post_id)} | {df.iloc[i].classification}":record_ids[i] for i in range(len(df))}
    pid=labelmap[st.selectbox('Choose post',list(labelmap))]
    item=df[df.internal_post_id==pid].iloc[0]
    st.text_area('Full post',value=str(item.content),height=230,disabled=True)
    l,r=st.columns(2)
    with l:st.write('**Existing human label:**',item.human_label or 'Not provided')
    with r:st.write('**Model classification:**',item.classification)
    st.write('**Model explanation:**',item.explanation or 'None')
    st.write('**Verbatim evidence:**',item.evidence or 'Not provided / not verifiable')
    earlier=fetch('SELECT researcher,decision,error_type,note,created FROM reviews WHERE run_id=? AND post_id=? ORDER BY id DESC',(rid,pid))
    if earlier:st.dataframe(pd.DataFrame(earlier),hide_index=True,use_container_width=True)
    with st.form('review_form'):
        decision=st.selectbox('Adjudicated label',list(LABELS))
        mistake=st.selectbox('Error / ambiguity type',['None','Incidental AI mention','Indirect impact missed','Relationship context misunderstood','AI technology unclear','Unsupported inference','Ambiguous codebook','Insufficient information','Other'])
        note=st.text_area('Researcher rationale / memo')
        if st.form_submit_button('Save review'):
            db.write('INSERT INTO reviews(run_id,post_id,researcher,decision,error_type,note,created) VALUES(?,?,?,?,?,?,?)',
                     (rid,pid,researcher,decision,mistake,note,db.now()))
            st.success('Adjudication saved (prior decisions preserved).')

elif page=='Compare & evaluate':
    if not runs:st.info('No runs available.');st.stop()
    idmap={f"#{r['id']} {r['name']} — {r['model']}":r['id'] for r in runs}
    label=st.selectbox('Evaluation run',list(idmap));rid=idmap[label]
    df=results_for(rid)
    if df.empty:st.stop()
    frame=df.copy()
    frame['human_label']=frame.human_label.fillna('').map(normalize)
    valid=frame[frame.human_label.isin(LABELS)&frame.classification.isin(LABELS)].copy()
    st.caption('Scores are descriptive and only reflect rows with valid human reference labels and valid model predictions. REVIEW is a third class, not automatically a negative.')
    if valid.empty:st.warning('No valid human reference labels. Import a spreadsheet with human labels for evaluation.')
    else:
        agreement=(valid.human_label==valid.classification).mean()
        truth=(valid.human_label=='INCLUDE'); predicted=(valid.classification=='INCLUDE')
        tp=int((truth&predicted).sum());fn=int((truth&~predicted).sum());fp=int((~truth&predicted).sum())
        c1,c2,c3,c4=st.columns(4)
        c1.metric('Exact 3-class agreement',f'{agreement:.1%}')
        c2.metric('INCLUDE recall',f'{tp/(tp+fn):.1%}' if tp+fn else 'N/A')
        c3.metric('INCLUDE precision',f'{tp/(tp+fp):.1%}' if tp+fp else 'N/A')
        c4.metric('Missed INCLUDE',fn)
        st.subheader('Confusion matrix (human rows, model columns)')
        st.dataframe(pd.crosstab(valid.human_label,valid.classification).reindex(index=LABELS,columns=LABELS,fill_value=0),use_container_width=True)
        st.caption('INCLUDE recall treats predicted REVIEW as not automatically included. A screening workflow that retains REVIEW for human assessment can separately measure retention recall.')
    st.subheader('Compare two runs on overlapping post IDs')
    labels=list(idmap)
    if len(labels)>1:
        first=st.selectbox('Run A',labels,index=0)
        second=st.selectbox('Run B',labels,index=1)
        a=results_for(idmap[first]);b=results_for(idmap[second])
        if not a.empty and not b.empty:
            r1=next(r for r in runs if r['id']==idmap[first]);r2=next(r for r in runs if r['id']==idmap[second])
            if r1['dataset_id']!=r2['dataset_id']:
                st.warning('Different dataset imports: matching by Reddit post ID may not guarantee identical texts. Inspect before interpreting.')
            comp=a[['post_id','content','classification']].rename(columns={'classification':'run_A','content':'text_A'}).merge(
                b[['post_id','content','classification']].rename(columns={'classification':'run_B','content':'text_B'}),on='post_id',how='inner')
            comp['identical_text']=comp.text_A==comp.text_B
            comp['changed']=comp.run_A!=comp.run_B
            st.metric('Changed model decisions (shared IDs)',int(comp.changed.sum()))
            st.dataframe(comp[['post_id','run_A','run_B','changed','identical_text']],hide_index=True,use_container_width=True)
            st.download_button('Download comparison',excel_bytes(comp),file_name='run_comparison.xlsx')

elif page=='Research journal':
    st.subheader('Research log')
    with st.form('journal'):
        title=st.text_input('Decision / meeting title')
        note=st.text_area('Research decision, rationale, or meeting notes')
        run_opts={'(none)':None,**{f"#{r['id']} {r['name']}":r['id'] for r in runs}}
        cb_opts={'(none)':None,**options(codebooks)}
        run_id=run_opts[st.selectbox('Attach to run',list(run_opts))]
        cb_id=cb_opts[st.selectbox('Attach to codebook',list(cb_opts))]
        if st.form_submit_button('Save journal entry'):
            if title.strip() and note.strip():
                db.write('INSERT INTO journal(created,researcher,title,note,run_id,codebook_id) VALUES(?,?,?,?,?,?)',(db.now(),researcher,title,note,run_id,cb_id))
                st.success('Entry saved.')
            else:st.error('Title and note are required.')
    entries=fetch('SELECT * FROM journal ORDER BY id DESC')
    if entries:st.dataframe(pd.DataFrame(entries)[['created','researcher','title','note','run_id','codebook_id']],hide_index=True,use_container_width=True)

elif page=='Export & backup':
    st.subheader('Export research data')
    st.warning('Exports and backups may contain full Reddit text and research annotations. Store and share them under lab policy. No API keys are stored in the database.')
    if runs:
        runlabels={f"#{r['id']} {r['name']}":r['id'] for r in runs}
        rid=runlabels[st.selectbox('Export run',list(runlabels))]
        frame=results_for(rid)
        if len(frame):
            st.download_button('Export predictions (.xlsx)',excel_bytes(frame),file_name=f'run_{rid}.xlsx')
        rev=reviews_for(rid)
        if rev:st.download_button('Export human adjudications (.xlsx)',excel_bytes(pd.DataFrame(rev)),file_name=f'reviews_{rid}.xlsx')
    st.subheader('Full database backup')
    st.write('Backup captures all datasets, post content, historical codebook versions, run results, researcher reviews, and journal entries.')
    if st.button('Create safe database snapshot'):
        # SQLite online backup avoids copying a potentially inconsistent WAL-backed file.
        snapshot=io.BytesIO()
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'research.sqlite3'
            with db.connect() as src, sqlite3.connect(target) as dst:src.backup(dst)
            snapshot.write(target.read_bytes())
        st.session_state.backup=snapshot.getvalue()
    if st.session_state.get('backup'):
        st.download_button('Download workspace backup (.sqlite3)',st.session_state.backup,file_name='relational_ai_workspace_backup.sqlite3',mime='application/octet-stream')
    st.info('Sharing with lab mates: send the application ZIP and approved research exports. Each installation has its own database. For live shared editing, a secured central deployment with login and a shared database is required; this local edition does not provide accounts, permissions, or real-time synchronization.')
