import app
import traceback

with app.app.test_request_context('/'):
    app.session['user_id'] = 1
    app.session['role'] = 'admin'
    try:
        app.run_analysis(1)
        print('run_analysis SUCCESS')
    except Exception as e:
        print('run_analysis FAILED')
        traceback.print_exc()

    try:
        app.generate_report(1)
        print('generate_report SUCCESS')
    except Exception as e:
        print('generate_report FAILED')
        traceback.print_exc()
