resource "aws_security_group" "group" {
  description = "Enable HTTP access"

  ingress = [{
    protocol    = "tcp"
    from_port   = 80
    to_port     = 80
    cidr_blocks = ["0.0.0.0/0"]
  }]
}

resource "aws_instance" "server" {
  ami                    = "ami-0319ef1a70c93d5c8"
  instance_type          = "t2.micro"
  vpc_security_group_ids = [aws_security_group.group.id]
}

output "publicIp" {
  value = aws_instance.server.public_ip
}

output "publicDns" {
  value = aws_instance.server.public_dns
}
