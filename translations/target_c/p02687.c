#include <stdio.h>
#include<string.h>

int main(void)
{
    char s[3];
    gets(s);
    (strcmp(s,"ABC")==0) ? printf("ARC") : printf("ABC");
}