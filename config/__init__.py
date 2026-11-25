"""Project configuration. PyMySQL stands in for mysqlclient, which has no Linux wheels."""

import pymysql

pymysql.install_as_MySQLdb()
