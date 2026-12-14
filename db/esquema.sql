CREATE TABLE usuarios (
    id INT PRIMARY KEY AUTO_INCREMENT,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    clave_hash VARCHAR(255) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE equipos (
    id INT PRIMARY KEY AUTO_INCREMENT,
    nombre VARCHAR(100) NOT NULL,
    tipo VARCHAR(20) NOT NULL,
    disponibles INT NOT NULL CHECK (disponibles >= 0)
) ENGINE=InnoDB;

CREATE TABLE prestamos (
    id INT PRIMARY KEY AUTO_INCREMENT,
    usuario_id INT NOT NULL,
    equipo_id INT NOT NULL,
    vence DATE NOT NULL,
    FOREIGN KEY (usuario_id) REFERENCES usuarios(id),
    FOREIGN KEY (equipo_id) REFERENCES equipos(id)
) ENGINE=InnoDB;

INSERT INTO equipos (nombre, tipo, disponibles) VALUES
    ('Proyector', 'corto', 1),
    ('Multimetro', 'extendido', 3);
