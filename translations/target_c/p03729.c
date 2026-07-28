#include <stdio.h>
#include <string.h>

int main(void)
{
    char a[11],b[11],c[11];
    scanf("%s%s%s",a,b,c);
    puts(a[strlen(a)-1]==b[0]&&b[strlen(b)-1]==c[0]?"YES":"NO");
    return 0;
}