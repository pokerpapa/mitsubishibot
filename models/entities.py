class ServiceRecord:
    def __init__(self, id_, client_name, phone, car_model, service_type, appointment_date, status="pending", telegram_id=None, username=None):
        self.id = id_
        self.client_name = client_name
        self.phone = phone
        self.car_model = car_model
        self.service_type = service_type
        self.appointment_date = appointment_date
        self.status = status
        self.telegram_id = telegram_id
        self.username = username
