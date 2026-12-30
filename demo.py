"""Run both review branches locally with deterministic stand-ins for the model."""
import json
import tempfile
from pathlib import Path
import crew

def demo():
    task = json.loads(Path(__file__).with_name('example.json').read_text(encoding='utf-8'))
    task.pop('action')
    crew.validate(task)
    with tempfile.TemporaryDirectory() as tmp:
        old = crew.STATE
        crew.STATE = Path(tmp)
        try:
            for desk in ('A3','B7'):
                def simulate(role, data, packets):
                    def model(path, body):
                        if role == 'draft':
                            packet = dict(lines=[2,3], result=f'Desk {desk}, 12 cartons.')
                        elif role == 'evidence':
                            packet = dict(lines=[2,3,4], facts='Approved B7 and 12 cartons.', exception='A3 is the return route.')
                        else:
                            passed='B7' in packets['draft']['result']
                            packet=dict(lines=[2,3], finding_1='Line 2 specifies B7.' if passed else 'The draft uses the return route.',
                                        pass_1=passed, finding_2='The count agrees with line 3.', pass_2=True)
                        return dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(packet)))])
                    return crew.worker(role,data,packets,model)
                out=crew.run(task,'fixture',invoke=simulate,admit=lambda slots: None)
                expected='rejected' if desk=='A3' else 'awaiting_host_check'
                assert out['receipt']['state']==expected
                print(out['packets']['draft']['result'], '->', expected)
        finally:
            crew.STATE=old

if __name__=='__main__':
    demo()
