BEGIN TRANSACTION;
CREATE TABLE accounts (
  key TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'checking', bank TEXT NOT NULL DEFAULT '');
INSERT INTO "accounts" VALUES('card:barclaycard:5555','Barclaycard Kreditkarte ••5555','credit_card','Barclaycard');
INSERT INTO "accounts" VALUES('card:barclaycard:9876','Barclaycard Kreditkarte ••9876','credit_card','Barclaycard');
CREATE TABLE categories (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, grp TEXT NOT NULL DEFAULT 'Other',
  color TEXT NOT NULL DEFAULT '#8a8f98', excluded INTEGER NOT NULL DEFAULT 0, role TEXT);
INSERT INTO "categories" VALUES(1,'Salary','Income','#008a17',0,NULL);
INSERT INTO "categories" VALUES(2,'Other income','Income','#00b894',0,NULL);
INSERT INTO "categories" VALUES(3,'Rent & housing','Fixed costs','#257de0',0,NULL);
INSERT INTO "categories" VALUES(4,'Utilities','Fixed costs','#f2a600',0,NULL);
INSERT INTO "categories" VALUES(5,'Insurance','Fixed costs','#6a4ce2',0,NULL);
INSERT INTO "categories" VALUES(6,'Phone & internet','Fixed costs','#00b894',0,NULL);
INSERT INTO "categories" VALUES(7,'Subscriptions','Fixed costs','#ee7fac',0,NULL);
INSERT INTO "categories" VALUES(8,'Groceries','Daily life','#008a17',0,NULL);
INSERT INTO "categories" VALUES(9,'Drugstore & health','Daily life','#ec4647',0,NULL);
INSERT INTO "categories" VALUES(10,'Transport','Daily life','#f47230',0,NULL);
INSERT INTO "categories" VALUES(11,'Dining out','Lifestyle','#f47230',0,NULL);
INSERT INTO "categories" VALUES(12,'Shopping','Lifestyle','#6a4ce2',0,NULL);
INSERT INTO "categories" VALUES(13,'Leisure & travel','Lifestyle','#257de0',0,NULL);
INSERT INTO "categories" VALUES(14,'Cash withdrawal','Other','#8a8f98',0,NULL);
INSERT INTO "categories" VALUES(15,'Fees & taxes','Other','#ec4647',0,NULL);
INSERT INTO "categories" VALUES(16,'Savings & investments','Transfers','#f2a600',1,NULL);
INSERT INTO "categories" VALUES(17,'Internal transfer','Transfers','#8a8f98',1,'internal_transfer');
INSERT INTO "categories" VALUES(18,'Card settlement','Transfers','#8a8f98',1,'card_settlement');
CREATE TABLE imports (
  id INTEGER PRIMARY KEY, file_name TEXT NOT NULL, imported_at TEXT NOT NULL, format TEXT NOT NULL,
  rows_total INTEGER NOT NULL, rows_new INTEGER NOT NULL, first_date TEXT, last_date TEXT);
INSERT INTO "imports" VALUES(1,'single.csv','2026-12-03T12:59:13','Barclaycard',2,2,'2025-02-01','2025-02-02');
INSERT INTO "imports" VALUES(2,'cards.csv','2026-12-03T12:59:13','Barclaycard',6,6,'2025-03-05','2025-03-07');
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "meta" VALUES('seeded','1');
INSERT INTO "meta" VALUES('card_settlement','1');
INSERT INTO "meta" VALUES('category_roles','1');
INSERT INTO "meta" VALUES('currency_identity','1');
CREATE TABLE recurring_status (
  key TEXT PRIMARY KEY, status TEXT NOT NULL, fingerprints TEXT NOT NULL DEFAULT '[]');
CREATE TABLE rules (
  id INTEGER PRIMARY KEY, pattern TEXT NOT NULL, field TEXT NOT NULL DEFAULT 'any',
  match_type TEXT NOT NULL DEFAULT 'contains', direction TEXT NOT NULL DEFAULT 'any',
  category_id INTEGER REFERENCES categories(id) ON DELETE CASCADE, tags TEXT NOT NULL DEFAULT '[]',
  position INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1);
INSERT INTO "rules" VALUES(1,'gehalt','any','contains','in',1,'[]',0,1);
INSERT INTO "rules" VALUES(2,'lohn','any','contains','in',1,'[]',1,1);
INSERT INTO "rules" VALUES(3,'lohn/gehalt','booking_text','contains','in',1,'[]',2,1);
INSERT INTO "rules" VALUES(4,'miete','any','contains','out',3,'[]',3,1);
INSERT INTO "rules" VALUES(5,'hausgeld','any','contains','out',3,'[]',4,1);
INSERT INTO "rules" VALUES(6,'stadtwerke','any','contains','out',4,'[]',5,1);
INSERT INTO "rules" VALUES(7,'strom','any','contains','out',4,'[]',6,1);
INSERT INTO "rules" VALUES(8,'rundfunk','any','contains','out',4,'[]',7,1);
INSERT INTO "rules" VALUES(9,'vattenfall','any','contains','out',4,'[]',8,1);
INSERT INTO "rules" VALUES(10,'e.on','any','contains','out',4,'[]',9,1);
INSERT INTO "rules" VALUES(11,'versicherung','any','contains','out',5,'[]',10,1);
INSERT INTO "rules" VALUES(12,'allianz','any','contains','out',5,'[]',11,1);
INSERT INTO "rules" VALUES(13,'huk-coburg','any','contains','out',5,'[]',12,1);
INSERT INTO "rules" VALUES(14,'krankenkasse','any','contains','out',5,'[]',13,1);
INSERT INTO "rules" VALUES(15,'telekom','any','contains','out',6,'[]',14,1);
INSERT INTO "rules" VALUES(16,'vodafone','any','contains','out',6,'[]',15,1);
INSERT INTO "rules" VALUES(17,'o2 ','any','contains','out',6,'[]',16,1);
INSERT INTO "rules" VALUES(18,'1&1','any','contains','out',6,'[]',17,1);
INSERT INTO "rules" VALUES(19,'netflix','any','contains','out',7,'[]',18,1);
INSERT INTO "rules" VALUES(20,'spotify','any','contains','out',7,'[]',19,1);
INSERT INTO "rules" VALUES(21,'disney plus','any','contains','out',7,'[]',20,1);
INSERT INTO "rules" VALUES(22,'apple.com','any','contains','out',7,'[]',21,1);
INSERT INTO "rules" VALUES(23,'audible','any','contains','out',7,'[]',22,1);
INSERT INTO "rules" VALUES(24,'rewe','counterparty','contains','out',8,'[]',23,1);
INSERT INTO "rules" VALUES(25,'edeka','counterparty','contains','out',8,'[]',24,1);
INSERT INTO "rules" VALUES(26,'aldi','counterparty','contains','out',8,'[]',25,1);
INSERT INTO "rules" VALUES(27,'lidl','counterparty','contains','out',8,'[]',26,1);
INSERT INTO "rules" VALUES(28,'kaufland','counterparty','contains','out',8,'[]',27,1);
INSERT INTO "rules" VALUES(29,'netto','counterparty','contains','out',8,'[]',28,1);
INSERT INTO "rules" VALUES(30,'penny','counterparty','contains','out',8,'[]',29,1);
INSERT INTO "rules" VALUES(31,'alnatura','counterparty','contains','out',8,'[]',30,1);
INSERT INTO "rules" VALUES(32,'denns','counterparty','contains','out',8,'[]',31,1);
INSERT INTO "rules" VALUES(33,'dm-drogerie','counterparty','contains','out',9,'[]',32,1);
INSERT INTO "rules" VALUES(34,'dm drogerie','counterparty','contains','out',9,'[]',33,1);
INSERT INTO "rules" VALUES(35,'rossmann','counterparty','contains','out',9,'[]',34,1);
INSERT INTO "rules" VALUES(36,'apotheke','counterparty','contains','out',9,'[]',35,1);
INSERT INTO "rules" VALUES(37,'db vertrieb','any','contains','out',10,'[]',36,1);
INSERT INTO "rules" VALUES(38,'deutsche bahn','any','contains','out',10,'[]',37,1);
INSERT INTO "rules" VALUES(39,'deutschlandticket','any','contains','out',10,'[]',38,1);
INSERT INTO "rules" VALUES(40,'aral','counterparty','contains','out',10,'[]',39,1);
INSERT INTO "rules" VALUES(41,'shell','counterparty','contains','out',10,'[]',40,1);
INSERT INTO "rules" VALUES(42,'esso','counterparty','contains','out',10,'[]',41,1);
INSERT INTO "rules" VALUES(43,'jet tankstelle','counterparty','contains','out',10,'[]',42,1);
INSERT INTO "rules" VALUES(44,'restaurant','any','contains','out',11,'[]',43,1);
INSERT INTO "rules" VALUES(45,'lieferando','any','contains','out',11,'[]',44,1);
INSERT INTO "rules" VALUES(46,'mcdonalds','any','contains','out',11,'[]',45,1);
INSERT INTO "rules" VALUES(47,'cafe','any','contains','out',11,'[]',46,1);
INSERT INTO "rules" VALUES(48,'amazon','any','contains','out',12,'[]',47,1);
INSERT INTO "rules" VALUES(49,'zalando','any','contains','out',12,'[]',48,1);
INSERT INTO "rules" VALUES(50,'ikea','any','contains','out',12,'[]',49,1);
INSERT INTO "rules" VALUES(51,'booking.com','any','contains','out',13,'[]',50,1);
INSERT INTO "rules" VALUES(52,'airbnb','any','contains','out',13,'[]',51,1);
INSERT INTO "rules" VALUES(53,'kino','any','contains','out',13,'[]',52,1);
INSERT INTO "rules" VALUES(54,'bargeldauszahlung','booking_text','contains','out',14,'[]',53,1);
INSERT INTO "rules" VALUES(55,'geldautomat','any','contains','out',14,'[]',54,1);
INSERT INTO "rules" VALUES(56,'abschluss','booking_text','contains','any',15,'[]',55,1);
INSERT INTO "rules" VALUES(57,'entgelt','any','contains','out',15,'[]',56,1);
INSERT INTO "rules" VALUES(58,'finanzamt','any','contains','any',15,'[]',57,1);
INSERT INTO "rules" VALUES(59,'sparplan','any','contains','out',16,'[]',58,1);
INSERT INTO "rules" VALUES(60,'depot','any','contains','out',16,'[]',59,1);
CREATE TABLE transaction_tags (
  transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
  tag TEXT NOT NULL, manual INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (transaction_id, tag));
INSERT INTO "transaction_tags" VALUES(8,'kids',1);
CREATE TABLE transactions (
  id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE,
  import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
  account_iban TEXT NOT NULL, account_name TEXT NOT NULL, booking_date TEXT NOT NULL, value_date TEXT NOT NULL,
  counterparty TEXT NOT NULL, counterparty_iban TEXT NOT NULL, counterparty_bic TEXT NOT NULL,
  booking_text TEXT NOT NULL, purpose TEXT NOT NULL, amount_cents INTEGER NOT NULL, currency TEXT NOT NULL,
  balance_cents INTEGER, bank_note TEXT NOT NULL, creditor_id TEXT NOT NULL, mandate_ref TEXT NOT NULL,
  category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
  category_manual INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
INSERT INTO "transactions" VALUES(1,'85eee398f3efcd952118f3aa5b4aaa8d',1,'card:barclaycard:5555','Barclaycard Kreditkarte ••5555','2025-02-01','2025-02-01','STREAMING','','','Belastung','STREAMING',-999,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(2,'9f47b869f540207575705145804a1ef8',1,'card:barclaycard:5555','Barclaycard Kreditkarte ••5555','2025-02-02','2025-02-02','BOOKS','','','Belastung','BOOKS',-1500,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(3,'ca529ab95fbb0de554daf63081214118',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-05','2025-03-05','AMAZON EU SARL','','','Belastung','AMAZON EU SARL',-2999,'EUR',NULL,'','','',12,0,'');
INSERT INTO "transactions" VALUES(4,'75ddcce086f70c8835d3fd5f34abe58d',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-05','2025-03-05','BAKERY','','','Belastung','BAKERY',-450,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(5,'9965068411b3cb86eaa8c8cefd965f71',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-05','2025-03-05','BAKERY','','','Belastung','BAKERY',-450,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(6,'6655828bfa77b3f14c02895f4499d28d',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-06','2025-03-06','CINEMA','','','Belastung','CINEMA',-1200,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(7,'8a12e46f90a39244e61692ac7c02b237',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-06','2025-03-06','CINEMA','','','Belastung','CINEMA',-1200,'EUR',NULL,'','','',NULL,0,'');
INSERT INTO "transactions" VALUES(8,'123a78106e94d0d46707a9a7463804e6',2,'card:barclaycard:9876','Barclaycard Kreditkarte ••9876','2025-03-07','2025-03-07','TRAIN','','','Belastung','TRAIN',-6000,'EUR',NULL,'','','',NULL,0,'second card');
CREATE INDEX transactions_date ON transactions(booking_date);
CREATE UNIQUE INDEX categories_role ON categories(role);
COMMIT;
