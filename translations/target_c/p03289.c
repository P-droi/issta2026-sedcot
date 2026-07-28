#include <stdio.h>
#include <string.h>

int main(void)
{
	char s[11];
	int f=0,t=0,i;
	scanf("%s",s);
	if(s[0]!='A')f=1;
	for(i=2;i<strlen(s)-1;i++)if(s[i]=='C')t++;
	if(t!=1)f=1;
	t=0;
	for(i=0;i<strlen(s);i++)if('a'>s[i]||s[i]>'z')t++;
	if(t!=2)f=1;
	puts(f?"WA":"AC");
	return 0;
}