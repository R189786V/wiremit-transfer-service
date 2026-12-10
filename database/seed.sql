INSERT INTO customers (full_name, email) VALUES
    ('Kelvin Murove', 'kelvin@example.com'),
    ('Tendai Moyo',   'tendai@example.com'),
    ('Rudo Chikwanha','rudo@example.com'),
    ('Farai Ncube',   'farai@example.com');

INSERT INTO recipients (customer_id, full_name, phone) VALUES
    (1, 'Peter Dube',     '+263771000001'),
    (1, 'Grace Sibanda',  '+263771000002'),
    (2, 'John Moyo',      '+263771000003'),
    (3, 'Chipo Mlambo',   '+263771000004'),
    (3, 'Tawanda Zhou',   '+263771000005');

INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
    (1, 1, 100.00, 3.00,  103.00,  'PENDING',   now() - interval '3 hours'),
    (1, 1,  50.00, 2.00,   52.00,  'PAID',      now() - interval '2 days'),
    (1, 2, 500.00, 15.00, 515.00,  'PAID',      now() - interval '5 days'),
    (1, 2,  10.00, 2.00,   12.00,  'FAILED',    now() - interval '10 days'),
    (1, 1, 200.00, 6.00,  206.00,  'PENDING',   now() - interval '20 minutes'),
    (2, 3, 1000.00, 30.00, 1030.00,'PAID',      now() - interval '1 day'),
    (2, 3,  75.00, 2.25,   77.25,  'CANCELLED', now() - interval '4 days'),
    (2, 3, 300.00, 9.00,  309.00,  'PENDING',   now() - interval '2 hours'),
    (3, 4, 150.00, 4.50,  154.50,  'PAID',      now() - interval '3 days'),
    (3, 5,  20.00, 2.00,   22.00,  'FAILED',    now() - interval '40 days'),
    (3, 4, 250.00, 7.50,  257.50,  'PAID',      now() - interval '6 hours');
